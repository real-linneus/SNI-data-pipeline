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
    def __init__(self, model_name: str = "llama3.1:8b", ollama_url: str = "http://localhost:11434"):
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
        prompt = f"""Du ska skapa en svensk affärsbeskrivning. Skriv DIREKT beskrivningen, utan förklaringar eller inledningar.

FÖRETAG: {company_name}

INNEHÅLL:
{website_content}

KRAV:
- Börja DIREKT med "{company_name} erbjuder..." eller "{company_name} specialiserar sig på..."
- Exakt 2-3 meningar om företagets tjänster
- Tredje person, ALDRIG "vi/våra/oss"
- Endast svenska
- INGEN inledning som "Här är..." eller "Beskrivning:"
- Fokusera på trädfällning, stubbfräsning, beskärning och andra arboristtjänster

Börja NU med beskrivningen:"""
        
        return prompt
    
    def filter_business_content(self, content: str) -> str:
        """Filter out non-business content from website text"""
        if not content:
            return ""
        
        # Split into sentences for processing (content has already been joined)
        # Use both sentence endings and common delimiters
        import re
        sentences = re.split(r'[.!?]\s+|\n+|\r+', content)
        business_lines = []
        
        # Patterns to exclude (cookies, GDPR, navigation, etc.) - more specific patterns
        exclude_patterns = [
            'cookie policy', 'gdpr', 'personuppgifter', 'integritetspolicy', 'sekretesspolicy',
            'användarvillkor', 'terms of service', 'privacy policy', 'dataskydd',
            'webbläsare', 'javascript', 'html', 'css', 'acceptera alla cookies',
            'nödvändiga cookies', 'statistik cookies', 'marknadsföringscookies',
            'logga in', 'registrera dig', 'sökfunktion', 'menyval',
            'följ oss på', 'sociala medier länkar', 'facebook sida', 'instagram profil',
            'footer länkar', 'header navigation', 'copyright', '© 2024', 'alla rättigheter förbehållna',
            'baserat på dina instruktioner', 'enligt instruktioner'
        ]
        
        # Patterns that indicate business content (keep these)
        business_patterns = [
            'trädfällning', 'stubbfräsning', 'beskärning', 'trädvård',
            'arborist', 'trädmästare', 'skog', 'timmer', 'ved',
            'häckklippning', 'trädgård', 'landskapsskötsel',
            'företag', 'verksamhet', 'tjänster', 'erbjuder', 'specialiserar',
            'år erfarenhet', 'professionell', 'kvalitet', 'säkerhet',
            'området', 'stockholm', 'göteborg', 'malmö', 'uppsala',
            'pris', 'offert', 'kostnad', 'kontakta oss', 'certifierad',
            'sektionsfällning', 'plantering', 'trädbesiktning', 'konsultation',
            'klättring', 'riggning', 'bortforsling', 'flisning', 'kund'
        ]
        
        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 10:  # Skip very short sentences
                continue
                
            sentence_lower = sentence.lower()
            
            # Skip sentences with exclude patterns (now more specific)
            skip_sentence = False
            for pattern in exclude_patterns:
                if pattern in sentence_lower:
                    skip_sentence = True
                    break
            
            if skip_sentence:
                continue
                
            # Keep sentences with business patterns or longer descriptive content
            if any(pattern in sentence_lower for pattern in business_patterns) or len(sentence) > 50:
                business_lines.append(sentence)
        
        # Join and limit length
        filtered_content = ' '.join(business_lines)
        
        # Limit content length (for larger models we can handle more)
        if len(filtered_content) > 8000:  # Increased for llama3.1:8b
            filtered_content = filtered_content[:8000] + "..."
            
        return filtered_content
    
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
            # Filter and clean the content first
            filtered_content = self.filter_business_content(website_content)
            
            if not filtered_content or len(filtered_content.strip()) < 20:
                return SummaryResult(
                    summary="",
                    model_used=self.model_name,
                    processing_time=time.time() - start_time,
                    success=False,
                    error_message="Insufficient business content after filtering"
                )
            
            prompt = self.create_business_summary_prompt(company_name, filtered_content)
            
            # Call Ollama API with optimized parameters for llama3.1:8b
            payload = {
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.2,  # Lower for more focused business descriptions
                    "top_p": 0.8,  # Focused sampling
                    "top_k": 30,   # More focused
                    "num_predict": 200,  # Shorter, more concise summaries
                    "repeat_penalty": 1.15,  # Stronger penalty for repetition
                    "stop": ["\n\n", "Slutsats:", "Sammanfattning:", "Baserat på", "Enligt", "Instruktioner"],
                    "num_ctx": 4096  # Larger context window for llama3.1:8b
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
        """Clean and format the AI-generated summary with enhanced filtering"""
        if not summary:
            return ""
        
        original_summary = summary
        
        # CRITICAL FIX: Remove incomplete AI prompt responses that got cut off
        # These are the exact problematic responses we need to filter out
        incomplete_responses = [
            "här är en kort och professionell beskrivning på svenska:",
            "här är en kort och professionell beskrivning på svenska:.",
            "här är en professionell beskrivning på svenska:",
            "här är en professionell beskrivning på svenska:.",
            "här är en kort beskrivning på svenska:",
            "här är en kort beskrivning på svenska:.",
        ]
        
        # Check if the entire summary is just an incomplete prompt response
        summary_lower = summary.strip().lower()
        if any(incomplete in summary_lower for incomplete in incomplete_responses):
            self.logger.warning(f"Detected incomplete AI response: {summary[:100]}...")
            return ""  # Return empty to indicate failure
        
        # Remove common AI artifacts and unwanted phrases - but keep business content
        unwanted_phrases = [
            "baserat på dina instruktioner", "enligt instruktioner", "enligt din begäran",
            "här är sammanfattningen", "här är en sammanfattning", "sammanfattning:", 
            "här är en professionell beskrivning på svenska:", "här är en professionell beskrivning",
            "beskrivning:", "detta företag", "den här webbplatsen", "webbplatsen", "webbsidan",
            "cookie", "gdpr", "personuppgifter", "integritetspolicy", "sekretesspolicy",
            "användarvillkor", "acceptera alla", "nödvändiga cookies", "alla rättigheter",
            "copyright", "följ oss", "kontakta oss för", "ring oss", "mejla oss",
            "facebook", "instagram", "twitter", "sociala medier", "logga in", "registrera",
            "navigering", "meny", "sök", "hem", "startsida", "om oss sida",
            "I understand", "based on the information", "according to", "it seems",
            "looking at", "jag förstår", "jag kan se", "enligt informationen"
        ]
        
        # Clean line by line
        lines = summary.split('\n')
        clean_lines = []
        
        for line in lines:
            line = line.strip()
            if len(line) < 10:  # Skip very short lines
                continue
                
            line_lower = line.lower()
            
            # Skip lines containing unwanted phrases
            if any(phrase in line_lower for phrase in unwanted_phrases):
                continue
            
            # Only keep lines that seem like proper business descriptions
            business_indicators = [
                'erbjuder', 'specialiserar', 'arbetar med', 'tillhandahåller', 'utför',
                'tjänster', 'service', 'företag', 'verksamhet', 'bedriver',
                'trädfällning', 'stubbfräsning', 'beskärning', 'trädvård', 'arborist',
                'år erfarenhet', 'professionell', 'kvalitet', 'områd', 'kund'
            ]
            
            if any(indicator in line_lower for indicator in business_indicators):
                clean_lines.append(line)
        
        if not clean_lines:
            # If no good lines found, try to extract from original
            # Look for sentences with company names or business terms
            sentences = original_summary.replace('\n', '. ').split('.')
            
            for sentence in sentences:
                sentence = sentence.strip()
                if len(sentence) > 20:
                    sentence_lower = sentence.lower()
                    if any(indicator in sentence_lower for indicator in ['erbjuder', 'specialiserar', 'företag', 'tjänster']):
                        if not any(phrase in sentence_lower for phrase in unwanted_phrases[:15]):  # Check main unwanted phrases
                            clean_lines = [sentence + '.']
                            break
        
        if not clean_lines:
            return ""
        
        # Join the clean lines
        summary = ' '.join(clean_lines)
        
        # Final cleanup
        summary = ' '.join(summary.split())  # Remove extra whitespace
        
        # Remove common prefixes that might still be there
        prefixes = ["Sammanfattning:", "Beskrivning:", "Företaget:", "Detta företag", "Den här"]
        for prefix in prefixes:
            if summary.startswith(prefix):
                summary = summary[len(prefix):].strip()
        
        # Ensure proper capitalization
        if summary and not summary[0].isupper():
            summary = summary[0].upper() + summary[1:]
        
        # Ensure proper sentence ending
        if summary and not summary.endswith('.'):
            summary += '.'
        
        # Limit length to 3 sentences maximum
        sentences = summary.split('.')
        if len(sentences) > 3:
            summary = '. '.join(sentences[:3]) + '.'
        
        # Final length check
        if len(summary) > 400:
            # Cut at word boundary
            words = summary.split()
            if len(words) > 50:
                summary = ' '.join(words[:50]) + '.'
        
        return summary.strip()
    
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
    logging.basicConfig(level=logging.INFO)
    
    summarizer = LocalAISummarizer()
    
    print("Testing Enhanced Local AI Summarizer...")
    print("=" * 50)
    print(f"Model: {summarizer.model_name}")
    print("=" * 50)
    
    test_result = summarizer.test_connection_and_model()
    
    print(f"Connection OK: {test_result['connection_ok']}")
    print(f"Model Available: {test_result['model_available']}")
    print(f"Test Success: {test_result['test_success']}")
    print(f"Processing Time: {test_result['processing_time']:.2f}s")
    
    if test_result['test_success']:
        print(f"\nGenerated Summary:\n{test_result['test_summary']}")
    else:
        print(f"\nTest Error: {test_result['test_error']}")
        
    # Test with problematic content similar to what caused issues
    if test_result['connection_ok']:
        print("\n" + "="*50)
        print("Testing with problematic content...")
        print("="*50)
        
        problematic_content = """
        Denna webbplats använder cookies för att förbättra din upplevelse. Vi använder nödvändiga cookies
        och statistikcookies. Acceptera alla cookies eller välj vilka du vill acceptera.
        
        Göteborg Stubbfräs AB erbjuder professionell stubbfräsning och trädfällning i Göteborgsområdet.
        Vi har över 15 års erfarenhet inom branschen och använder modern utrustning.
        
        Kontakta oss för kostnadsfri offert. Följ oss på Facebook och Instagram.
        © 2024 Alla rättigheter förbehållna.
        """
        
        result = summarizer.summarize_business_content("Göteborg Stubbfräs AB", problematic_content)
        if result.success:
            print(f"Cleaned Summary: {result.summary}")
        else:
            print(f"Failed: {result.error_message}")


if __name__ == "__main__":
    main()