"""
Document loader module for processing various file formats.
Supports: PDF, DOCX, PPTX, XLSX, TXT, MD, CSV, and images.
"""

import os
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
import mimetypes

from app.utils.logger import logger
from app.config import get_settings


@dataclass
class Document:
    """
    Represents a processed document with content and metadata.
    
    Attributes:
        content: The extracted text content
        metadata: Additional information about the document
    """
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Ensure metadata has required fields."""
        if "source" not in self.metadata:
            self.metadata["source"] = "unknown"


class DocumentLoader:
    """
    Unified document loader supporting multiple file formats.
    
    Automatically detects file type and uses appropriate extraction method.
    """
    
    # Mapping of file extensions to loader methods
    SUPPORTED_FORMATS = {
        ".pdf": "_load_pdf",
        ".docx": "_load_docx",
        ".doc": "_load_docx",  # Will attempt with docx loader
        ".pptx": "_load_pptx",
        ".ppt": "_load_pptx",  # Will attempt with pptx loader
        ".xlsx": "_load_xlsx",
        ".xls": "_load_xlsx",  # Will attempt with xlsx loader
        ".txt": "_load_text",
        ".md": "_load_text",
        ".csv": "_load_csv",
        ".png": "_load_image",
        ".jpg": "_load_image",
        ".jpeg": "_load_image",
        ".gif": "_load_image",
        ".bmp": "_load_image",
        ".tiff": "_load_image",
    }
    
    def __init__(self, ocr_processor=None, vision_processor=None):
        """
        Initialize document loader.
        
        Args:
            ocr_processor: Optional OCR processor for image/scanned docs
            vision_processor: Optional vision processor for image understanding
        """
        self.settings = get_settings()
        self.ocr_processor = ocr_processor
        self.vision_processor = vision_processor
    
    def load(self, file_path: str) -> List[Document]:
        """
        Load a document from the given file path.
        
        Args:
            file_path: Path to the file to load
            
        Returns:
            List of Document objects (some formats may produce multiple docs)
            
        Raises:
            ValueError: If file format is not supported
            FileNotFoundError: If file doesn't exist
        """
        path = Path(file_path)
        
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        extension = path.suffix.lower()
        
        if extension not in self.SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported file format: {extension}. "
                f"Supported formats: {list(self.SUPPORTED_FORMATS.keys())}"
            )
        
        loader_method = getattr(self, self.SUPPORTED_FORMATS[extension])
        logger.info(f"Loading document: {path.name} (format: {extension})")
        
        try:
            documents = loader_method(path)
            logger.info(f"Loaded {len(documents)} document(s) from {path.name}")
            return documents
        except Exception as e:
            logger.error(f"Error loading {path.name}: {str(e)}")
            raise
    
    def load_directory(self, directory_path: str) -> List[Document]:
        """
        Load all supported documents from a directory.
        
        Args:
            directory_path: Path to the directory
            
        Returns:
            List of all loaded documents
        """
        path = Path(directory_path)
        
        if not path.is_dir():
            raise NotADirectoryError(f"Not a directory: {directory_path}")
        
        documents = []
        
        for file_path in path.rglob("*"):
            if file_path.is_file() and file_path.suffix.lower() in self.SUPPORTED_FORMATS:
                try:
                    docs = self.load(str(file_path))
                    documents.extend(docs)
                except Exception as e:
                    logger.warning(f"Skipping {file_path.name}: {str(e)}")
        
        logger.info(f"Loaded {len(documents)} documents from {directory_path}")
        return documents
    
    def _load_pdf(self, path: Path) -> List[Document]:
        """Load PDF document, extracting text from each page."""
        from pypdf import PdfReader
        
        documents = []
        reader = PdfReader(str(path))
        
        for page_num, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            
            # If no text extracted and OCR is available, try OCR
            if not text.strip() and self.ocr_processor:
                logger.debug(f"Page {page_num} has no text, attempting OCR")
                text = self._ocr_pdf_page(path, page_num)
            
            if text.strip():
                documents.append(Document(
                    content=text,
                    metadata={
                        "source": str(path),
                        "filename": path.name,
                        "page": page_num,
                        "total_pages": len(reader.pages),
                        "format": "pdf"
                    }
                ))
        
        return documents
    
    def _ocr_pdf_page(self, path: Path, page_num: int) -> str:
        """Extract text from a PDF page using OCR."""
        if not self.ocr_processor:
            return ""
        
        try:
            from pdf2image import convert_from_path
            
            # Convert specific page to image
            images = convert_from_path(
                str(path),
                first_page=page_num,
                last_page=page_num,
                dpi=200
            )
            
            if images:
                return self.ocr_processor.extract_text(images[0])
        except Exception as e:
            logger.warning(f"OCR failed for page {page_num}: {str(e)}")
        
        return ""
    
    def _load_docx(self, path: Path) -> List[Document]:
        """Load Word document."""
        from docx import Document as DocxDocument
        
        doc = DocxDocument(str(path))
        
        # Extract text from paragraphs
        paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
        
        # Extract text from tables
        table_texts = []
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells)
                if row_text.strip():
                    table_texts.append(row_text)
        
        content = "\n\n".join(paragraphs)
        if table_texts:
            content += "\n\n" + "\n".join(table_texts)
        
        return [Document(
            content=content,
            metadata={
                "source": str(path),
                "filename": path.name,
                "format": "docx"
            }
        )]
    
    def _load_pptx(self, path: Path) -> List[Document]:
        """Load PowerPoint presentation, one document per slide."""
        from pptx import Presentation
        
        prs = Presentation(str(path))
        documents = []
        
        for slide_num, slide in enumerate(prs.slides, start=1):
            texts = []
            
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    texts.append(shape.text)
            
            content = "\n".join(texts)
            
            if content.strip():
                documents.append(Document(
                    content=content,
                    metadata={
                        "source": str(path),
                        "filename": path.name,
                        "slide": slide_num,
                        "total_slides": len(prs.slides),
                        "format": "pptx"
                    }
                ))
        
        return documents
    
    def _load_xlsx(self, path: Path) -> List[Document]:
        """Load Excel spreadsheet, one document per sheet."""
        import pandas as pd
        
        documents = []
        
        # Read all sheets
        excel_file = pd.ExcelFile(str(path))
        
        for sheet_name in excel_file.sheet_names:
            df = pd.read_excel(excel_file, sheet_name=sheet_name)
            
            # Convert dataframe to text representation
            content = df.to_string(index=False)
            
            if content.strip():
                documents.append(Document(
                    content=content,
                    metadata={
                        "source": str(path),
                        "filename": path.name,
                        "sheet": sheet_name,
                        "rows": len(df),
                        "columns": list(df.columns),
                        "format": "xlsx"
                    }
                ))
        
        return documents
    
    def _load_csv(self, path: Path) -> List[Document]:
        """Load CSV file."""
        import pandas as pd
        
        df = pd.read_csv(str(path))
        content = df.to_string(index=False)
        
        return [Document(
            content=content,
            metadata={
                "source": str(path),
                "filename": path.name,
                "rows": len(df),
                "columns": list(df.columns),
                "format": "csv"
            }
        )]
    
    def _load_text(self, path: Path) -> List[Document]:
        """Load plain text or markdown file."""
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        
        return [Document(
            content=content,
            metadata={
                "source": str(path),
                "filename": path.name,
                "format": path.suffix.lstrip(".")
            }
        )]
    
    def _load_image(self, path: Path) -> List[Document]:
        """
        Load image file using OCR and optionally vision understanding.
        
        Combines OCR text extraction with vision-based description.
        """
        texts = []
        
        # Try OCR first
        if self.ocr_processor:
            from PIL import Image
            
            image = Image.open(str(path))
            ocr_text = self.ocr_processor.extract_text(image)
            
            if ocr_text.strip():
                texts.append(f"[OCR Text]\n{ocr_text}")
        
        # Try vision understanding
        if self.vision_processor:
            vision_text = self.vision_processor.describe_image(str(path))
            
            if vision_text.strip():
                texts.append(f"[Image Description]\n{vision_text}")
        
        content = "\n\n".join(texts) if texts else "[Image with no extractable content]"
        
        return [Document(
            content=content,
            metadata={
                "source": str(path),
                "filename": path.name,
                "format": path.suffix.lstrip("."),
                "type": "image"
            }
        )]
