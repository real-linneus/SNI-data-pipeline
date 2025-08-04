#!/usr/bin/env python3
"""
Local AI Summarizer using Ollama
Provides Swedish business content summarization using local LLM models
"""

import requests
import json
import logging
import time
from typing import Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class SummaryResult:
    """Result of AI summarization"""
    summary: str
    model_used: str
    processing_time: float
    success: bool
    error_message: Optional[str] = None


class LocalAISummarizer:
    def __init__(self, model_name: str = "mistral:7b", ollama_url: str = "http://localhost:11434"):
        """
        Initialize the local AI summarizer
        
        Args:
            model_name: Name of the Ollama model to use
            ollama_url: URL of the Ollama server
        """
        self.model_name = model_name
        self.ollama_url = ollama_url
        self.logger = logging.getLogger(__name__)
        
    def check_ollama_connection(self) -> bool:
        """Check if Ollama server is running and model is available"""
        try:
            # Check if Ollama is running
            response = requests.get(f"{self.ollama_url}/api/tags", timeout=5)
            if response.status_code != 200:
                return False
                
            # Check if our model is available
            models = response.json().get('models', [])
            model_names = [model['name'] for model in models]
            
            if self.model_name not in model_names:
                self.logger.warning(f"Model {self.model_name} not found. Available models: {model_names}")
                return False
                
            return True
            
        except Exception as e:
            self.logger.error(f"Error checking Ollama connection: {e}")
            return False
    
    def create_business_summary_prompt(self, company_name: str, website_content: str) -> str:
        """Create a Swedish-focused prompt for business summarization"""
        prompt = f"""Du MÅSTE svara ENDAST på svenska. Skriv en professionell sammanfattning på svenska för detta trädvårdsföretag.

Företag: {company_name}

Information:
{website_content}

VIKTIGT: 
- Svara ENDAST på svenska
- Använd ENDAST tredje person (exempel: "{company_name} erbjuder", "{company_name} specialiserar sig på")
- Använd ALDRIG första person ("Vi erbjuder", "Vi är", "Våra tjänster")
- Skriv exakt 2-3 meningar som beskriver:
  * Vilka tjänster de erbjuder
  * Deras specialområden  
  * Målgrupp/område

Använd korrekt svenska stavning och grammatik. Skriv bara sammanfattningen på svenska, inget annat."""
        
        return prompt
    
    def summarize_business_content(self, company_name: str, website_content: str) -> SummaryResult:
        """
        Summarize business website content using local LLM
        
        Args:
            company_name: Name of the company
            website_content: Raw website content to summarize
            
        Returns:
            SummaryResult with summary and metadata
        """
        start_time = time.time()
        
        # Check connection first
        if not self.check_ollama_connection():
            return SummaryResult(
                summary="",
                model_used=self.model_name,
                processing_time=time.time() - start_time,
                success=False,
                error_message="Ollama server not available or model not found"
            )
        
        try:
            # Limit content length to avoid token overflow (roughly 3000 words)
            if len(website_content) > 12000:
                website_content = website_content[:12000] + "..."
            
            prompt = self.create_business_summary_prompt(company_name, website_content)
            
            # Call Ollama API
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.3,  # Slightly higher for more creativity
                    "top_p": 0.9,
                    "top_k": 40,
                    "num_predict": 500,  # More tokens to allow completion after thinking
                    "repeat_penalty": 1.1,  # Reduce repetition
                    "stop": ["\n\n\n", "Tack", "Hej"]  # Remove </think> from stop tokens
                }
            }
            
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json=payload,
                timeout=60  # Reasonable timeout for local processing
            )
            
            if response.status_code != 200:
                return SummaryResult(
                    summary="",
                    model_used=self.model_name,
                    processing_time=time.time() - start_time,
                    success=False,
                    error_message=f"API error: {response.status_code}"
                )
            
            result = response.json()
            raw_summary = result.get('response', '').strip()
            
            # Debug: log the raw response for troubleshooting
            self.logger.debug(f"Raw AI response: {raw_summary[:200]}...")
            
            # Clean up the summary
            summary = self.clean_summary(raw_summary)
            
            processing_time = time.time() - start_time
            
            self.logger.info(f"Successfully summarized {company_name} in {processing_time:.2f}s")
            
            return SummaryResult(
                summary=summary,
                model_used=self.model_name,
                processing_time=processing_time,
                success=True
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            self.logger.error(f"Error summarizing {company_name}: {e}")
            
            return SummaryResult(
                summary="",
                model_used=self.model_name,
                processing_time=processing_time,
                success=False,
                error_message=str(e)
            )
    
    def clean_summary(self, summary: str) -> str:
        """Clean and format the AI-generated summary"""
        if not summary:
            return ""
        
        # Handle DeepSeek R1's thinking tags with enhanced extraction
        if "<think>" in summary:
            # First try to extract content after </think> tag
            parts = summary.split("</think>")
            if len(parts) > 1:
                summary = parts[1].strip()
            else:
                # If there's only thinking, extract from within thinking content
                thinking_content = summary.replace("<think>", "").replace("</think>", "")
                
                # Look for Swedish summary sentences within the thinking
                lines = thinking_content.split('\n')
                summary_candidates = []
                
                for line in lines:
                    line = line.strip()
                    if len(line) > 50:  # Longer threshold for better summaries
                        # Enhanced Swedish business patterns
                        swedish_patterns = [
                            'erbjuder', 'specialiserar', 'arbetar med', 'tillhandahåller',
                            'tjänster', 'företag', 'verksamhet', 'kunder', 'området',
                            'tjänst', 'service', 'sysslar med', 'fokuserar på', 
                            'inriktar sig på', 'ger', 'utför', 'bedriver'
                        ]
                        
                        # Avoid thinking/reasoning patterns
                        avoid_patterns = [
                            'jag ska', 'jag behöver', 'jag tänker', 'låt mig', 'so i need',
                            'okay', 'alright', 'looking at', 'i see', 'let me', 'i need to',
                            'the information', 'based on', 'it seems', 'it looks like',
                            'given that', 'so the', 'this means', 'therefore'
                        ]
                        
                        # Check if line contains Swedish business content
                        has_swedish_content = any(pattern in line.lower() for pattern in swedish_patterns)
                        has_avoid_patterns = any(pattern in line.lower() for pattern in avoid_patterns)
                        
                        if has_swedish_content and not has_avoid_patterns:
                            # Prefer lines that end with proper punctuation
                            if line.endswith('.') or line.endswith('!'):
                                summary_candidates.append(line)
                            elif len(line) > 100:  # Or very descriptive lines
                                summary_candidates.append(line + '.')
                
                # Pick the best candidate - prioritize longer, complete sentences
                if summary_candidates:
                    # Sort by length and completeness
                    summary_candidates.sort(key=lambda x: (len(x), x.count('.')), reverse=True)
                    summary = summary_candidates[0]
                else:
                    # Last resort: create a simple summary from company name and basic info
                    company_mention = ""
                    for line in lines:
                        if any(word in line.lower() for word in ['företag', 'erbjuder', 'tjänster']):
                            company_mention = line.strip()
                            break
                    summary = company_mention[:200] + "." if company_mention else ""
        
        # Remove common AI response prefixes
        prefixes_to_remove = [
            "Sammanfattning:",
            "Här är sammanfattningen:",
            "Företaget",
            "Detta företag"
        ]
        
        for prefix in prefixes_to_remove:
            if summary.startswith(prefix):
                summary = summary[len(prefix):].strip()
        
        # Ensure it starts with company name or capitalize first letter
        if summary and not summary[0].isupper():
            summary = summary[0].upper() + summary[1:]
        
        # Remove excessive whitespace
        summary = ' '.join(summary.split())
        
        # Limit length to reasonable summary size
        if len(summary) > 500:
            # Try to cut at sentence boundary
            sentences = summary.split('.')
            summary = sentences[0]
            if len(sentences) > 1 and len(summary) < 200:
                summary += '. ' + sentences[1]
            summary += '.'
        
        return summary
    
    def test_connection_and_model(self) -> Dict[str, Any]:
        """Test the connection and model with a simple Swedish text"""
        test_company = "Träd & Trädgård AB"
        test_content = """
        Träd & Trädgård AB erbjuder professionella tjänster inom trädfällning, stubbfräsning och beskärning. 
        Vi arbetar i Stockholmsområdet och har över 15 års erfarenhet. Kontakta oss för kostnadsfri offert.
        """
        
        result = self.summarize_business_content(test_company, test_content)
        
        return {
            "connection_ok": self.check_ollama_connection(),
            "model_available": self.model_name,
            "test_summary": result.summary if result.success else None,
            "test_success": result.success,
            "test_error": result.error_message,
            "processing_time": result.processing_time
        }


def main():
    """Test the AI summarizer"""
    logging.basicConfig(level=logging.DEBUG)
    
    summarizer = LocalAISummarizer()
    
    print("Testing Local AI Summarizer...")
    print("=" * 50)
    
    test_result = summarizer.test_connection_and_model()
    
    print(f"Connection OK: {test_result['connection_ok']}")
    print(f"Model: {test_result['model_available']}")
    print(f"Test Success: {test_result['test_success']}")
    print(f"Processing Time: {test_result['processing_time']:.2f}s")
    
    if test_result['test_success']:
        print(f"Test Summary: {test_result['test_summary']}")
    else:
        print(f"Test Error: {test_result['test_error']}")


if __name__ == "__main__":
    main()