"""
OCR processor for extracting text from images and scanned documents.
Uses Tesseract OCR with preprocessing for better accuracy.
"""

from typing import Optional, Union
from pathlib import Path
import io

from app.utils.logger import logger


class OCRProcessor:
    """
    OCR processor using Tesseract for text extraction.
    
    Features:
    - Image preprocessing for better accuracy
    - Support for multiple languages
    - Confidence-based filtering
    """
    
    def __init__(self, language: str = "eng"):
        """
        Initialize OCR processor.
        
        Args:
            language: Tesseract language code (default: English)
        """
        self.language = language
        
        # Check if Tesseract is available
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            self.pytesseract = pytesseract
            logger.info("OCR processor initialized with Tesseract")
        except Exception as e:
            logger.warning(f"Tesseract not available: {e}. OCR will be disabled.")
            self.pytesseract = None
    
    @property
    def is_available(self) -> bool:
        """Check if OCR is available."""
        return self.pytesseract is not None
    
    def extract_text(
        self,
        image: Union[str, Path, "Image.Image"],  # noqa: F821
        preprocess: bool = True
    ) -> str:
        """
        Extract text from an image.
        
        Args:
            image: Path to image or PIL Image object
            preprocess: Whether to preprocess image for better OCR
            
        Returns:
            Extracted text string
        """
        if not self.is_available:
            logger.warning("OCR not available, returning empty string")
            return ""
        
        from PIL import Image
        
        # Load image if path provided
        if isinstance(image, (str, Path)):
            image = Image.open(str(image))
        
        # Preprocess image for better OCR
        if preprocess:
            image = self._preprocess_image(image)
        
        try:
            # Extract text with Tesseract
            text = self.pytesseract.image_to_string(
                image,
                lang=self.language,
                config='--oem 3 --psm 3'  # Use best OCR engine mode
            )
            
            # Clean up the text
            text = self._clean_text(text)
            
            logger.debug(f"Extracted {len(text)} characters via OCR")
            return text
            
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            return ""
    
    def extract_with_confidence(
        self,
        image: Union[str, Path, "Image.Image"],  # noqa: F821
        min_confidence: float = 60.0
    ) -> str:
        """
        Extract text with confidence filtering.
        
        Args:
            image: Path to image or PIL Image object
            min_confidence: Minimum confidence threshold (0-100)
            
        Returns:
            Extracted text with low-confidence words filtered
        """
        if not self.is_available:
            return ""
        
        from PIL import Image
        
        if isinstance(image, (str, Path)):
            image = Image.open(str(image))
        
        image = self._preprocess_image(image)
        
        try:
            # Get detailed OCR data
            data = self.pytesseract.image_to_data(
                image,
                lang=self.language,
                output_type=self.pytesseract.Output.DICT
            )
            
            # Filter by confidence
            words = []
            current_line = []
            last_line_num = -1
            
            for i, word in enumerate(data['text']):
                conf = float(data['conf'][i])
                line_num = data['line_num'][i]
                
                if conf >= min_confidence and word.strip():
                    if line_num != last_line_num and current_line:
                        words.append(' '.join(current_line))
                        current_line = []
                    current_line.append(word)
                    last_line_num = line_num
            
            if current_line:
                words.append(' '.join(current_line))
            
            text = '\n'.join(words)
            text = self._clean_text(text)
            
            logger.debug(f"Extracted {len(text)} chars with confidence >= {min_confidence}")
            return text
            
        except Exception as e:
            logger.error(f"Confidence-based OCR failed: {e}")
            return self.extract_text(image)
    
    def _preprocess_image(self, image: "Image.Image") -> "Image.Image":  # noqa: F821
        """
        Preprocess image for better OCR results.
        
        Applies:
        - Grayscale conversion
        - Contrast enhancement
        - Denoising
        """
        from PIL import Image, ImageEnhance, ImageFilter
        
        # Convert to grayscale
        if image.mode != 'L':
            image = image.convert('L')
        
        # Enhance contrast
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(2.0)
        
        # Apply slight sharpening
        image = image.filter(ImageFilter.SHARPEN)
        
        # Resize if image is too small (improves OCR)
        min_dimension = 1000
        width, height = image.size
        
        if width < min_dimension or height < min_dimension:
            scale = max(min_dimension / width, min_dimension / height)
            new_size = (int(width * scale), int(height * scale))
            image = image.resize(new_size, Image.Resampling.LANCZOS)
        
        return image
    
    def _clean_text(self, text: str) -> str:
        """Clean up OCR output."""
        import re
        
        # Remove excessive whitespace
        text = re.sub(r'[ \t]+', ' ', text)
        
        # Normalize line endings
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # Remove common OCR artifacts
        text = re.sub(r'[|]', 'I', text)  # Common OCR mistake
        
        return text.strip()
