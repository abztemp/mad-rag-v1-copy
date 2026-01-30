"""
Vision processor for understanding images using multimodal LLMs.
Describes charts, diagrams, and other visual content.
"""

import base64
from pathlib import Path
from typing import Optional, Union

from app.config import get_settings
from app.utils.logger import logger


class VisionProcessor:
    """
    Vision processor using multimodal LLMs for image understanding.
    
    Generates descriptions of visual content that can't be captured by OCR,
    such as charts, diagrams, photos, and graphical elements.
    """
    
    # Prompt for describing images
    DEFAULT_PROMPT = """Analyze this image and provide a detailed description that would help 
someone understand its content without seeing it. Include:

1. What type of image this is (chart, diagram, photo, screenshot, etc.)
2. The main subject or topic
3. Any text visible in the image
4. Key data points or information if it's a chart/graph
5. Important visual elements or relationships shown

Be thorough but concise. Focus on information that would be useful for answering 
questions about this content later."""
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize vision processor.
        
        Args:
            api_key: API key for vision model (default from config)
        """
        settings = get_settings()
        
        # Vision models: Gemini and OpenAI support vision. Groq doesn't.
        self.provider = settings.llm_provider if settings.llm_provider in ["gemini", "openai"] else "openai"
        self.model = settings.vision_model
        self.enabled = settings.enable_vision
        
        if self.provider == "gemini":
            self.api_key = api_key or settings.gemini_api_key
        else:
            self.api_key = api_key or settings.openai_api_key
        
        if not self.api_key:
            logger.warning("No API key provided. Vision processing will be disabled.")
            self.enabled = False
        
        if self.enabled:
            if self.provider == "gemini":
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self.client = genai
            else:
                from openai import OpenAI
                self.client = OpenAI(api_key=self.api_key)
            
            logger.info(f"Vision processor initialized: provider={self.provider}, model={self.model}")
    
    @property
    def is_available(self) -> bool:
        """Check if vision processing is available."""
        return self.enabled and self.api_key is not None
    
    def describe_image(
        self,
        image: Union[str, Path, bytes],
        prompt: Optional[str] = None,
        max_tokens: int = 500
    ) -> str:
        """
        Generate a description of an image.
        
        Args:
            image: Path to image, URL, or base64 bytes
            prompt: Custom prompt for describing the image
            max_tokens: Maximum tokens in response
            
        Returns:
            Text description of the image
        """
        if not self.is_available:
            logger.warning("Vision not available, returning empty description")
            return ""
        
        prompt = prompt or self.DEFAULT_PROMPT
        
        try:
            # Prepare image data
            image_data = self._prepare_image(image)
            
            # Call vision API
            if self.provider == "gemini":
                response = self.client.generate_content([
                    prompt,
                    self._get_image_for_gemini(image_data)
                ])
                description = response.text
            else:
                # OpenAI
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {"url": image_data}
                                }
                            ]
                        }
                    ],
                    max_tokens=max_tokens
                )
                description = response.choices[0].message.content
            
            logger.debug(f"Generated image description: {len(description)} chars")
            
            return description
            
        except Exception as e:
            logger.error(f"Vision processing failed: {e}")
            return ""
    
    def _get_image_for_gemini(self, image_data: str):
        """Convert image data to Gemini format."""
        if image_data.startswith("data:"):
            # Base64 encoded
            parts = image_data.split(",")
            if len(parts) == 2:
                mime_type = parts[0].split(":")[1].split(";")[0]
                import base64
                image_bytes = base64.b64decode(parts[1])
                return {"mime_type": mime_type, "data": image_bytes}
        elif image_data.startswith(("http://", "https://")):
            # URL
            return image_data
        
        return image_data
    
    def analyze_chart(self, image: Union[str, Path, bytes]) -> str:
        """
        Specialized analysis for charts and graphs.
        
        Extracts data points, trends, and key insights.
        """
        chart_prompt = """Analyze this chart or graph and extract the following:

1. Chart type (bar, line, pie, scatter, etc.)
2. Title and axis labels
3. All data points or values shown (be specific with numbers)
4. Key trends or patterns
5. Any notable outliers or highlights
6. The main conclusion or insight from this chart

Format the extracted data in a structured way that would be useful for 
answering questions about this chart later."""
        
        return self.describe_image(image, prompt=chart_prompt, max_tokens=800)
    
    def analyze_diagram(self, image: Union[str, Path, bytes]) -> str:
        """
        Specialized analysis for diagrams and flowcharts.
        
        Extracts structure, relationships, and flow.
        """
        diagram_prompt = """Analyze this diagram or flowchart and describe:

1. The type of diagram (flowchart, architecture diagram, org chart, etc.)
2. All nodes/elements and their labels
3. Connections and relationships between elements
4. The flow or sequence if applicable
5. Any groupings or hierarchies
6. The overall purpose or what it represents

Be thorough in capturing all elements and their relationships."""
        
        return self.describe_image(image, prompt=diagram_prompt, max_tokens=800)
    
    def _prepare_image(self, image: Union[str, Path, bytes]) -> str:
        """
        Prepare image for API call.
        
        Converts to base64 data URL if needed.
        """
        # If it's a URL, return as-is
        if isinstance(image, str) and image.startswith(('http://', 'https://')):
            return image
        
        # If it's a path, read and encode
        if isinstance(image, (str, Path)):
            path = Path(image)
            
            if not path.exists():
                raise FileNotFoundError(f"Image not found: {path}")
            
            with open(path, "rb") as f:
                image_bytes = f.read()
            
            # Detect MIME type
            mime_type = self._get_mime_type(path)
        else:
            # Assume bytes
            image_bytes = image
            mime_type = "image/png"  # Default
        
        # Encode to base64
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        
        return f"data:{mime_type};base64,{base64_image}"
    
    def _get_mime_type(self, path: Path) -> str:
        """Get MIME type from file extension."""
        extension = path.suffix.lower()
        
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".bmp": "image/bmp",
            ".webp": "image/webp",
            ".tiff": "image/tiff",
        }
        
        return mime_map.get(extension, "image/png")
