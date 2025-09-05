#!/usr/bin/env python3
"""
Company Website Analysis Script (Stage 2)
Scrapes validated websites for contact information and analyzes services offered.
This script expects curated data with validated websites from the discovery stage.

Usage: python analyze_company_websites.py <input_csv_file>
       python analyze_company_websites.py --all
"""

import pandas as pd
import requests
from bs4 import BeautifulSoup
import re
import time
import logging
import json
from pathlib import Path
from typing import Dict, List
from datetime import datetime
import sys
from urllib.parse import urljoin
import random
from local_ai_summarizer import LocalAISummarizer


class CompanyWebsiteAnalyzer:
    def __init__(self, enable_ai_summaries: bool = True):
        self.setup_logging()
        
        # Define exclusion list for Swedish directional/descriptive words that are not actual cities
        self.excluded_swedish_words = {
            'SÖDRA', 'ÖSTRA', 'TRÄDET', 'VÄSTRA', 'STORA', 'NORRA', 'VÄSTER', 'ÖSTER',
            'NORR', 'SÖDER', 'LILLA', 'MELLAN', 'FRÄMRE', 'BAKRE'
        }
        
        self.load_swedish_cities()
        
        # Initialize AI summarizer if enabled
        self.enable_ai_summaries = enable_ai_summaries
        self.ai_summarizer = None
        if enable_ai_summaries:
            try:
                self.ai_summarizer = LocalAISummarizer()
                self.logger.info("AI summarization enabled")
            except Exception as e:
                self.logger.warning(f"Failed to initialize AI summarizer: {e}. AI summaries will be disabled.")
                self.enable_ai_summaries = False
        
        # Service keywords for classification
        self.service_keywords = {
            'trädfällning': ['trädfällning', 'fällning', 'trädfall', 'trädfälling'],
            'stubbfräsning': ['stubbfräsning', 'stubb', 'stubbar', 'stubbfräs'],
            'beskärning': ['beskärning', 'trimming', 'klippning', 'gallring', 'toppning'],
            'häckklippning': ['häckklippning', 'häck', 'häckar', 'buskklippning', 'häckbeskärning'],
            'bortforsling': ['bortforsling', 'bortforslning', 'transport', 'avhämtning', 'hämtar', 'forslar bort', 'kör bort'],
            'kostnadsfri_offert': ['kostnadsfri offert', 'gratis offert', 'kostnadsfritt', 'kostnadsfri konsultation', 'fri offert', 'offert utan kostnad']
        }
        
        # Service area keywords that indicate multi-city service
        self.service_area_keywords = [
            'vi arbetar i', 'vi jobbar i', 'vi verkar i', 'vi täcker', 'vi betjänar',
            'vårt område', 'vårt verksamhetsområde', 'tjänster i', 'service i',
            'hela', 'runt', 'omkring', 'närområdet', 'regionen', 'länet',
            'stockholm och', 'göteborg och', 'malmö och', 'och omgivning',
            'och närområde', 'samt', 'även i', 'också i',
            # Additional regional keywords
            'skåne och', 'småland och', 'dalarna och', 'värmland och',
            'norrland och', 'götaland och', 'svealand och'
        ]
        
        # Headers for web requests
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'sv-SE,sv;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        # Statistics tracking
        self.stats = {
            'companies_processed': 0,
            'websites_scraped': 0,
            'emails_found': 0,
            'phones_found': 0,
            'services_classified': 0,
            'scraping_failed': 0,
            'no_website_to_scrape': 0,
            'multi_city_companies': 0,
            'total_city_additions': 0,
            'new_city_files_created': 0,
            'ai_summaries_generated': 0,
            'ai_summaries_failed': 0,
            'ai_summaries_skipped': 0
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "website_analysis.log"
        log_file.parent.mkdir(exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def load_swedish_cities(self):
        """Load Swedish city names from the existing Cities directory."""
        self.swedish_cities = set()
        self.city_to_file_mapping = {}
        
        base_dir = Path(__file__).parent.parent
        cities_dir = base_dir / "data" / "processed" / "Cities"
        
        if cities_dir.exists():
            csv_files = list(cities_dir.glob("*.csv"))
            for csv_file in csv_files:
                # Extract city name from filename (format: 001_CITYNAME_N_companies_timestamp.csv)
                filename_parts = csv_file.stem.split('_')
                if len(filename_parts) >= 2:
                    city_name = filename_parts[1].upper()
                    
                    # Skip excluded Swedish directional/descriptive words
                    if city_name not in self.excluded_swedish_words:
                        self.swedish_cities.add(city_name)
                        self.city_to_file_mapping[city_name] = csv_file
                        
                        # Also add normalized versions
                        city_normalized = city_name.replace('Å', 'A').replace('Ä', 'A').replace('Ö', 'O')
                        if city_normalized not in self.excluded_swedish_words:
                            self.swedish_cities.add(city_normalized)
                    
        self.logger.info(f"Loaded {len(self.swedish_cities)} Swedish city names for service area detection")
        
        # Add common Swedish geographical terms
        self.geographical_terms = {
            # Major cities
            'STOCKHOLM', 'GÖTEBORG', 'MALMÖ', 'UPPSALA', 'VÄSTERÅS', 'ÖREBRO', 'LINKÖPING',
            'HELSINGBORG', 'JÖNKÖPING', 'NORRKÖPING', 'LUND', 'UMEÅ', 'GÄVLE', 'BORÅS',
            
            # City designations
            'STOCKHOLM STAD', 'GÖTEBORGS STAD', 'MALMÖ STAD',
            
            # Counties (län)
            'STOCKHOLMS LÄN', 'VÄSTRA GÖTALANDS LÄN', 'SKÅNE LÄN', 'UPPSALA LÄN',
            'ÖSTERGÖTLANDS LÄN', 'JÖNKÖPINGS LÄN', 'KRONOBERGS LÄN', 'KALMAR LÄN',
            'GOTLANDS LÄN', 'BLEKINGE LÄN', 'KRISTIANSTADS LÄN', 'MALMÖHUS LÄN',
            'HALLANDS LÄN', 'VÄRMLANDS LÄN', 'ÖREBRO LÄN', 'VÄSTMANLANDS LÄN',
            'DALARNAS LÄN', 'KOPPARBERGS LÄN', 'GÄVLEBORGS LÄN', 'VÄSTERNORRLANDS LÄN',
            'JÄMTLANDS LÄN', 'VÄSTERBOTTENS LÄN', 'NORRBOTTENS LÄN',
            
            # Regional names (standalone)
            'SKÅNE', 'SMÅLAND', 'VÄSTERGÖTLAND', 'ÖSTERGÖTLAND', 'DALARNA', 'VÄRMLAND',
            'NÄRKE', 'SÖDERMANLAND', 'UPPLAND', 'VÄSTMANLAND', 'GÄSTRIKLAND', 'HÄLSINGLAND',
            'HÄRJEDALEN', 'JÄMTLAND', 'MEDELPAD', 'ÅNGERMANLAND', 'VÄSTERBOTTEN', 'NORRBOTTEN',
            'GOTLAND', 'ÖLAND', 'BLEKINGE', 'HALLAND', 'BOHUSLÄN', 'DALSLAND',
            
            # Regional variations
            'NORRLAND', 'MELLANSVERIGE', 'SYDSVERIGE', 'GÖTALAND', 'SVEALAND',
            'VÄSTRA GÖTALAND', 'ÖSTRA GÖTALAND'
        }
        
        # Merge with loaded cities, but exclude Swedish directional words
        filtered_geographical_terms = {term for term in self.geographical_terms 
                                     if term not in self.excluded_swedish_words}
        self.swedish_cities.update(filtered_geographical_terms)
    
    def respect_rate_limit(self, base_delay: float = 0.3):
        """Add respectful delay between requests."""
        delay = base_delay + random.uniform(0.1, 0.3)
        time.sleep(delay)
    
    def extract_emails(self, text: str, website_url: str = '', company_name: str = '') -> List[str]:
        """Extract GDPR-compliant business email addresses - STRICT whitelist approach."""
        # Pre-process text to separate concatenated contact info
        text = self.preprocess_contact_text(text)
        
        # STRICT whitelist of allowed email prefixes (before @)
        allowed_prefixes = [
            # Generic business emails
            'info', 'kontakt', 'contact', 'mail', 'email', 'hej', 'hello',
            # Service-related
            'offert', 'beställning', 'order', 'booking', 'bokning',
            'kundservice', 'support', 'service', 'hjälp', 'help',
            # Administrative
            'admin', 'administration', 'office', 'kontor',
            'reception', 'reception', 'mottagning',
            # Sales & business
            'försäljning', 'sales', 'sälj', 'business', 'företag', 'foretag',
            'kund', 'customer', 'kundtjänst',
            # Communication
            'kommunikation', 'communication', 'press', 'media',
            # Work-related generic terms
            'arbete', 'work', 'jobb', 'tjänst', 'tjänster', 'services'
        ]
        
        # Add company name parts to allowed prefixes if provided
        company_prefixes = []
        if company_name:
            # Extract company name parts (words longer than 2 characters)
            company_parts = re.findall(r'[A-Za-z]{3,}', company_name.lower())
            # Filter out common words that could be personal names AND Swedish first names
            exclude_words = {
                'ab', 'aktiebolag', 'och', 'for', 'the', 'and', 'eller', 'med',
                # Swedish first names that might appear in company names
                'anders', 'erik', 'johan', 'lars', 'nils', 'per', 'jan', 'peter', 
                'mikael', 'thomas', 'daniel', 'marcus', 'oscar', 'alexander', 'gustav', 
                'karl', 'magnus', 'viktor', 'anton', 'felix', 'emil', 'oliver', 'william', 
                'hugo', 'isak', 'elias', 'adam', 'liam', 'noah', 'lucas', 'alfred', 
                'ludvig', 'leon', 'albin', 'axel', 'david', 'oskar', 'jorg'
            }
            company_prefixes = [part for part in company_parts if part not in exclude_words]
        
        # Combine all allowed prefixes
        all_allowed_prefixes = allowed_prefixes + company_prefixes
        
        # Extract emails using STRICT whitelist approach
        all_emails = []
        
        # Create pattern for allowed prefixes only
        allowed_pattern = '|'.join(re.escape(prefix) for prefix in all_allowed_prefixes)
        
        # Pattern 1: Direct match of allowed prefixes with any domain  
        pattern1 = rf'\b(?:{allowed_pattern})@[A-Za-z0-9åäöÅÄÖ.-]+\.[A-Za-z]{{2,6}}\b'
        matches1 = re.findall(pattern1, text, re.IGNORECASE | re.MULTILINE)
        all_emails.extend(matches1)
        
        # Pattern 2: If we have company website, also look for any email from that domain
        company_domain_emails = []
        if website_url:
            try:
                from urllib.parse import urlparse
                parsed_url = urlparse(website_url)
                domain = parsed_url.netloc.lower()
                
                if domain.startswith('www.'):
                    domain = domain[4:]
                
                if domain and '.' in domain:
                    # Look for allowed prefixes + company domain specifically
                    escaped_domain = re.escape(domain)
                    domain_pattern = rf'\b(?:{allowed_pattern})@{escaped_domain}\b'
                    domain_matches = re.findall(domain_pattern, text, re.IGNORECASE)
                    company_domain_emails.extend(domain_matches)
                    
                    # Also look for general pattern: any email from company domain
                    # but we'll validate the prefix later
                    general_domain_pattern = rf'\b[A-Za-z][A-Za-z0-9._-]*@{escaped_domain}\b'
                    general_matches = re.findall(general_domain_pattern, text, re.IGNORECASE)
                    company_domain_emails.extend(general_matches)
                    
            except Exception:
                pass
        
        all_emails.extend(company_domain_emails)
        
        # Pattern 3: Contextual emails - but still must match allowed prefixes
        contextual_patterns = [
            rf'(?:kontakt|contact|email|mail|e-post|skicka)[\s:]+(?:{allowed_pattern})@[A-Za-z0-9åäöÅÄÖ.-]+\.[A-Za-z]{{2,6}}',
            rf'(?:mailto:)(?:{allowed_pattern})@[A-Za-z0-9åäöÅÄÖ.-]+\.[A-Za-z]{{2,6}}',
            rf'href=["\']mailto:(?:{allowed_pattern})@[A-Za-z0-9åäöÅÄÖ.-]+\.[A-Za-z]{{2,6}}["\']'
        ]
        
        for pattern in contextual_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE | re.MULTILINE)
            all_emails.extend(matches)
        
        # Pattern 4: Contextual emails from company domain (broader context)
        if website_url:
            try:
                from urllib.parse import urlparse
                parsed_url = urlparse(website_url)
                domain = parsed_url.netloc.lower()
                
                if domain.startswith('www.'):
                    domain = domain[4:]
                
                if domain and '.' in domain:
                    escaped_domain = re.escape(domain)
                    contextual_domain_patterns = [
                        rf'(?:kontakt|contact|email|mail|e-post|skicka)[\s:]+[A-Za-z][A-Za-z0-9._-]*@{escaped_domain}\b',
                        rf'(?:mailto:)[A-Za-z][A-Za-z0-9._-]*@{escaped_domain}\b',
                        rf'href=["\']mailto:[A-Za-z][A-Za-z0-9._-]*@{escaped_domain}["\']'
                    ]
                    
                    for pattern in contextual_domain_patterns:
                        matches = re.findall(pattern, text, re.IGNORECASE | re.MULTILINE)
                        all_emails.extend(matches)
                        
            except Exception:
                pass
        
        # Filter and validate emails
        filtered_emails = []
        exclude_patterns = ['noreply', 'no-reply', 'donotreply', 'test', 'example', 'spam']
        valid_tlds = ['.se', '.nu', '.com', '.net', '.org', '.info', '.biz', '.eu']
        
        for email in all_emails:
            email_lower = email.lower().strip()
            
            # Clean email - remove any prefix text like "e-post:"
            email_clean = re.sub(r'^[^a-z]*([a-z][a-z0-9._-]*@[a-z0-9.-]+\.[a-z]{2,6}).*$', r'\1', email_lower)
            if email_clean != email_lower:
                email_lower = email_clean
            
            # Skip emails that start with numbers
            if re.match(r'^\d+', email_lower):
                continue
            
            # Clean up emails with suffixes appended
            if re.search(r'\.(se|nu|com|net|org|info|biz|eu)[a-z]+$', email_lower):
                match = re.search(r'^([A-Za-z][A-Za-z0-9._%+-]*@[A-Za-z0-9åäöÅÄÖ.-]+\.(?:se|nu|com|net|org|info|biz|eu))', email_lower)
                if match:
                    email_lower = match.group(1)
                else:
                    continue
            
            # Ensure valid TLD
            if not any(email_lower.endswith(tld) for tld in valid_tlds):
                continue
            
            # Skip excluded patterns
            if any(pattern in email_lower for pattern in exclude_patterns):
                continue
            
            # FINAL VALIDATION: Check if email is acceptable
            local_part = email_lower.split('@')[0]
            domain_part = email_lower.split('@')[1]
            
            # Get company domain for comparison
            company_domain = None
            if website_url:
                try:
                    from urllib.parse import urlparse
                    parsed_url = urlparse(website_url)
                    company_domain = parsed_url.netloc.lower()
                    if company_domain.startswith('www.'):
                        company_domain = company_domain[4:]
                except Exception:
                    pass
            
            # Accept email if:
            # 1. Prefix is in our whitelist (any domain), OR
            # 2. Email is from company domain and passes basic checks
            prefix_in_whitelist = local_part.lower() in [prefix.lower() for prefix in all_allowed_prefixes]
            
            from_company_domain = company_domain and domain_part.lower() == company_domain.lower()
            
            # For company domain emails that aren't in whitelist, check for personal names (GDPR)
            if from_company_domain and not prefix_in_whitelist:
                # Must not look like personal name
                personal_name_patterns = [
                    r'^[a-z]+\.[a-z]+$',  # firstname.lastname
                    r'^[a-z]{2,10}\d{2,4}$',  # name with birth year
                    # Common Swedish first names (expanded list)
                    r'^(anders|erik|johan|lars|nils|per|jan|peter|mikael|thomas|daniel|marcus|oscar|alexander|gustav|karl|magnus|viktor|anton|felix|emil|oliver|william|hugo|isak|elias|adam|liam|noah|lucas|alfred|ludvig|leon|albin|axel|sigrid|anna|maria|margareta|elisabeth|eva|birgitta|kristina|helena|marie|ingrid|linnea|emma|julia|elin|ida|alice|amanda|isabella|sara|ellen|astrid|ebba|wilma|maja|klara|lisa|olivia|alva|agnes|alma|elsa|stella|clara|lilly|david|oskar|jorg|joerg|andreas|mattias|patrik|stefan|christer|robert|martin|jonas|christian|henrik)$'
                ]
                
                # Skip if looks like personal name
                if any(re.match(pattern, local_part.lower()) for pattern in personal_name_patterns):
                    continue
            
            # Accept if either condition is met
            if prefix_in_whitelist or from_company_domain:
                filtered_emails.append(email_lower)
        
        return list(set(filtered_emails))  # Remove duplicates
    
    def final_email_filter(self, emails: List[str]) -> List[str]:
        """STRICT final filter - only allow emails with approved prefixes before CSV writing."""
        # Define the exact same whitelist as in extract_emails
        approved_prefixes = [
            # Generic business emails
            'info', 'kontakt', 'contact', 'mail', 'email', 'hej', 'hello',
            # Service-related
            'offert', 'beställning', 'order', 'booking', 'bokning',
            'kundservice', 'support', 'service', 'hjälp', 'help',
            # Administrative
            'admin', 'administration', 'office', 'kontor',
            'reception', 'mottagning',
            # Sales & business
            'försäljning', 'sales', 'sälj', 'business', 'företag', 'foretag',
            'kund', 'customer', 'kundtjänst',
            # Communication
            'kommunikation', 'communication', 'press', 'media',
            # Work-related generic terms
            'arbete', 'work', 'jobb', 'tjänst', 'tjänster', 'services'
        ]
        
        final_approved = []
        
        for email in emails:
            if not email or not isinstance(email, str):
                continue
                
            # Clean email - remove any artifacts
            email_clean = email.lower().strip()
            
            # Remove any remaining "e-post:" prefixes or similar artifacts
            email_clean = re.sub(r'^[^a-z]*([a-z][a-z0-9._-]*@[a-z0-9.-]+\.[a-z]{2,6}).*$', r'\1', email_clean)
            
            # Remove quotes, semicolons, and extra whitespace
            email_clean = re.sub(r'[";\']\s*', '', email_clean).strip()
            
            # Validate email format
            if not re.match(r'^[a-z][a-z0-9._-]*@[a-z0-9.-]+\.[a-z]{2,6}$', email_clean):
                continue
            
            # Extract local part (before @)
            local_part = email_clean.split('@')[0].lower()
            
            # STRICT CHECK: Local part must exactly match one of our approved prefixes
            if local_part in [prefix.lower() for prefix in approved_prefixes]:
                final_approved.append(email_clean)
            else:
                self.logger.debug(f"FINAL FILTER REJECTED: '{email_clean}' - local part '{local_part}' not in approved prefixes")
        
        self.logger.info(f"Final email filter: {len(emails)} -> {len(final_approved)} emails")
        return final_approved
    
    def preprocess_contact_text(self, text: str) -> str:
        """Preprocess text to separate concatenated contact information."""
        # Replace common concatenation patterns with spaces
        patterns = [
            # Remove "e-post:" prefix from emails
            (r'\be-?post\s*:\s*([a-z][a-z0-9._-]*@[a-z0-9.-]+\.[a-z]{2,6})', r'\1'),
            # Handle other concatenations
            (r'(e-?post)([a-z]+@[a-z0-9.-]+\.[a-z]{2,6})', r'\1 \2'),
            
            # telefon + phone number + e-post + email (like "telefon0706-860895e-postcarlgugis@gmail.com")
            (r'(telefon|phone|tel)(\d[\d\s-]*)(e-?post|email|mail)', r'\1 \2 \3 '),
            # phone number directly followed by email keywords
            (r'(\d{6,})(e-?post|email|mail)([a-z])', r'\1 \2 \3'),
            # email directly preceded by phone
            (r'(telefon|phone|tel)(\d[\d\s-]*)([a-z]+@)', r'\1 \2 \3'),
            
            # Email with website domain concatenated (like "info@domain.seskicka") 
            # SAFER: Only match specific trailing words, not all characters
            (r'([a-z]+@[a-z0-9.-]+\.(se|nu|net|org|info|biz|eu))(skicka|kontakt|mail|meddelande|oss)', r'\1 \3'),
            # Numbers prefixed to emails (like "42info@domain.se")
            (r'(\d+)([a-z]+@)', r'\1 \2'),
            
            # Swedish contact words concatenated before emails
            (r'(kontakta?|mejla?|maila?|skicka)([a-z]+@[a-z0-9.-]+\.[a-z]{2,6})', r'\1 \2'),
        ]
        
        processed_text = text
        for pattern, replacement in patterns:
            processed_text = re.sub(pattern, replacement, processed_text, flags=re.IGNORECASE)
        
        return processed_text
    
    def extract_phone_numbers(self, text: str) -> List[str]:
        """Extract Swedish phone numbers from text with improved patterns."""
        # Pre-process text to separate concatenated contact info
        text = self.preprocess_contact_text(text)
        
        # Enhanced Swedish phone number patterns - always require leading 0 for Swedish numbers
        patterns = [
            # Full international format with flexible spacing
            r'\+46[\s-]?[1-9]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}',
            # Mobile numbers with mandatory leading 0 and flexible spacing
            r'\b07[0-9][\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b',
            r'\b07[0-9][\s-]?\d{2}[\s-]?\d{2}[\s-]?\d{2}\b',
            # Stockholm area (08) with mandatory leading 0 and flexible spacing
            r'\b08[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
            r'08[\s-]+\d{1,4}[\s-]+\d{3}',  # For cases like "08 - 6240 003"
            # General landline patterns with mandatory leading 0
            r'\b0[1-9]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
            # Context-aware patterns (after telefon/tel/phone keywords) - more permissive
            r'(?:telefon|tel|phone|mobil|ring)[\s:]*(\+?46[\s-]?\d{2,3}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
            r'(?:telefon|tel|phone|mobil|ring)[\s:]*([07]\d{2,3}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
            # Href tel: patterns (from HTML links)
            r'tel:([+]?46[\s-]?\d{2,3}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
            r'tel:(0[1-9]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
            # Pattern specifically for 10-digit numbers that might be missing leading 0
            r'(?<!\d)(7[0-9]\d{8})(?!\d)',  # 10 digits starting with 7 (mobile without 0)
            r'(?<!\d)([1-9]\d{8})(?!\d)',   # 9 digits for landlines without 0
            # Continuous digit patterns (like the 0735347855 case)
            r'\b(0[1-9]\d{8})\b',           # 10 digits with leading 0
        ]
        
        phone_numbers = []
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            # Handle both grouped and non-grouped matches
            if matches:
                if isinstance(matches[0], tuple):
                    phone_numbers.extend([match for match in matches if match])
                else:
                    phone_numbers.extend(matches)
        
        # Clean and validate phone numbers
        cleaned_phones = []
        for phone in phone_numbers:
            if isinstance(phone, tuple):
                phone = phone[0] if phone[0] else phone[1] if len(phone) > 1 else ''
            
            if not phone:
                continue
                
            # Remove all non-digit characters except +
            cleaned = re.sub(r'[^\d+]', '', str(phone))
            
            # Skip obviously invalid numbers (like years, IDs, organization numbers, etc.)
            if re.match(r'^(19|20)\d{2}$', cleaned) or re.match(r'^\d{4}$', cleaned):
                continue
            
            # Skip Swedish organization numbers (format: NNNNNN-NNNN or 10 digits starting with 5)
            if (re.match(r'^5[0-9]{9}$', cleaned) or  # 10-digit org numbers starting with 5
                re.match(r'^5[0-9]{5}[0-9]{4}$', cleaned) or  # Alternative format
                re.match(r'^[0-9]{6}[0-9]{4}$', cleaned) and cleaned[0] in '5678'):  # Common org number ranges
                continue
            
            # Swedish phone numbers should be 8-12 digits (including country code)
            if 8 <= len(cleaned) <= 12:
                # Normalize to standard format with proper leading 0
                if cleaned.startswith('+46'):
                    cleaned_phones.append(cleaned)
                elif cleaned.startswith('0'):
                    cleaned_phones.append(cleaned)
                elif len(cleaned) == 9 and cleaned.startswith(('1', '2', '3', '4', '5', '6', '8', '9')):
                    # 9-digit landline missing leading 0
                    cleaned_phones.append('0' + cleaned)
                elif len(cleaned) == 9 and cleaned.startswith('7'):
                    # 9-digit mobile missing leading 0
                    cleaned_phones.append('0' + cleaned)
                elif len(cleaned) == 10 and not cleaned.startswith('0'):
                    # 10-digit number missing leading 0 - add it
                    cleaned_phones.append('0' + cleaned)
        
        return list(set(cleaned_phones))  # Remove duplicates
    
    def classify_services(self, text: str) -> Dict[str, bool]:
        """Classify what services a company offers based on text analysis."""
        if not text:
            return {service: False for service in self.service_keywords.keys()}
        
        text_lower = text.lower()
        services = {}
        
        for service, keywords in self.service_keywords.items():
            found = any(keyword in text_lower for keyword in keywords)
            services[service] = found
        
        return services
    
    def detect_service_areas(self, text: str) -> List[str]:
        """Detect what cities/areas a company serves based on website text."""
        if not text:
            return []
        
        text_upper = text.upper()
        detected_cities = set()
        
        # Clean the text for better matching
        # Replace common Swedish characters
        text_clean = text_upper.replace('Å', 'A').replace('Ä', 'A').replace('Ö', 'O')
        
        # RELAXED APPROACH: Look for direct city mentions without strict context requirements
        for city in self.swedish_cities:
            if len(city) > 4 and city not in self.excluded_swedish_words:  # Skip short city names and excluded words
                # Look for city names in various natural contexts (more permissive)
                city_patterns = [
                    f" {city} ",      # Space before and after
                    f" {city},",      # Space before, comma after  
                    f" {city}.",      # Space before, period after
                    f"I {city}",      # In [city]
                    f"{city} OCH",    # [city] and
                    f"{city} SAMT",   # [city] as well as
                    f"{city} KOMMUN", # [city] municipality
                    f"{city} STAD",   # [city] city
                    f", {city}",      # Comma before (list item)
                    f"- {city}",      # Dash before (list item)
                    f"• {city}",      # Bullet before (list item)
                    f"\n{city}",      # New line before (list item)
                    f"({city})",      # In parentheses
                    f"{city}:",       # Colon after (headline/section)
                ]
                
                if any(pattern in text_clean for pattern in city_patterns):
                    # More lenient context check - if it's on the same page as service-related content, include it
                    # We're already on a business website, so most city mentions are likely service-related
                    
                    # Only exclude cities mentioned in obviously non-service contexts
                    non_service_indicators = [
                        'FÖDDA I', 'FÖDD I', 'FRÅN', 'KOMMER FRÅN', 'UPPVUXEN I',
                        'STUDERAT I', 'UTBILDNING I', 'TIDIGARE I', 'TIDIGARE VERKSAM I',
                        'BOSATT I', 'BOR I', 'HEMMA I', 'PRIVAT',
                        'HISTORIA', 'HISTORIK', 'BAKGRUND', 'OM OSS'
                    ]
                    
                    city_index = text_clean.find(city)
                    exclude_city = False
                    
                    if city_index != -1:
                        # Check for non-service context in a smaller window (50 chars)
                        context_start = max(0, city_index - 50)
                        context_end = min(len(text_clean), city_index + len(city) + 50)
                        context = text_clean[context_start:context_end]
                        
                        # Only exclude if explicitly mentioned in personal/non-business context
                        if any(indicator in context for indicator in non_service_indicators):
                            exclude_city = True
                    
                    if not exclude_city:
                        detected_cities.add(city)
        
        # ENHANCED: Look for specific service area patterns (keep existing patterns)
        service_patterns = [
            # Explicit service patterns (existing)
            r'VI\s+(?:ARBETAR|JOBBAR|VERKAR|TÄCKER|BETJÄNAR)\s+I\s+([A-ZÅÄÖ\s,]+)',
            r'TJÄNSTER\s+I\s+([A-ZÅÄÖ\s,]+)',
            r'SERVICE\s+I\s+([A-ZÅÄÖ\s,]+)',
            r'HELA\s+([A-ZÅÄÖ\s]+(?:LÄN|REGION))',
            r'([A-ZÅÄÖ]+)\s+OCH\s+OMGIVNING',
            r'([A-ZÅÄÖ]+)\s+OCH\s+NÄROMRÅDE',
            r'RUNT\s+([A-ZÅÄÖ\s]+)',
            r'OMKRING\s+([A-ZÅÄÖ\s]+)',
            
            # NEW: More flexible patterns without strict prefixes
            r'(?:BLAND\s+ANNAT\s+I|INKLUSIVE|EXEMPELVIS\s+I|SÅSOM\s+I)\s+([A-ZÅÄÖ\s,]+)',
            r'(?:KUNDER\s+I|UPPDRAG\s+I|PROJEKT\s+I)\s+([A-ZÅÄÖ\s,]+)',
            r'(?:ÖVER\s+HELA|I\s+HELA)\s+([A-ZÅÄÖ\s]+(?:LÄN|REGION|OMRÅDET))',
            
            # List patterns - cities mentioned in lists
            r'([A-ZÅÄÖ]{5,})\s*,\s*([A-ZÅÄÖ]{5,})\s*,\s*([A-ZÅÄÖ]{5,})',  # City1, City2, City3
            r'([A-ZÅÄÖ]{5,})\s*-\s*([A-ZÅÄÖ]{5,})\s*-\s*([A-ZÅÄÖ]{5,})',  # City1 - City2 - City3
            r'([A-ZÅÄÖ]{5,})\s+SAMT\s+([A-ZÅÄÖ]{5,})',                     # City1 samt City2
        ]
        
        for pattern in service_patterns:
            matches = re.findall(pattern, text_clean)
            for match in matches:
                if isinstance(match, tuple):
                    # Handle multiple capture groups (from list patterns)
                    for submatch in match:
                        if submatch and submatch.strip():
                            self._process_city_match(submatch.strip(), detected_cities)
                else:
                    # Single match
                    self._process_city_match(match.strip(), detected_cities)
        
        # Filter out very short city names and return meaningful results
        filtered_cities = []
        for city in detected_cities:
            if len(city) > 4:  # Only include meaningful city names (5+ chars)
                filtered_cities.append(city)
        
        return sorted(list(set(filtered_cities)))
    
    def _process_city_match(self, match_text: str, detected_cities: set):
        """Helper method to process a matched city text and extract valid cities."""
        # Split on common separators and check each part
        potential_cities = re.split(r'[,\s]+(?:OCH|SAMT|\&|\+|/)', match_text)
        for potential_city in potential_cities:
            potential_city = potential_city.strip()
            
            # Clean up common suffixes that might be attached
            potential_city = re.sub(r'\s+(?:KOMMUN|STAD|LÄN|OMRÅDET|REGION)$', '', potential_city)
            
            if potential_city in self.swedish_cities and len(potential_city) > 4:
                detected_cities.add(potential_city)
    
    def add_company_to_city_files(self, company_data: pd.Series, additional_cities: List[str]):
        """Add company entry to enhanced CSV files for detected service cities."""
        if not additional_cities:
            return
            
        base_dir = Path(__file__).parent.parent
        enhanced_dir = base_dir / "data" / "processed" / "Cities_enhanced"
        enhanced_dir.mkdir(parents=True, exist_ok=True)  # Ensure directory exists
        cities_added = 0
        
        for city in additional_cities:
            try:
                # Find existing enhanced file for this city or create new one
                city_files = list(enhanced_dir.glob(f"*_{city}_*_analyzed_*.csv"))
                
                if city_files:
                    # Add to existing enhanced file
                    latest_file = max(city_files, key=lambda f: f.stat().st_mtime)
                    
                    # Read existing file
                    try:
                        existing_df = pd.read_csv(latest_file, dtype={'phones': str})
                        
                        # Check if company already exists in this city file
                        company_name = company_data['organisationsnamn_bv_ren']
                        if not existing_df[existing_df['organisationsnamn_bv_ren'] == company_name].empty:
                            self.logger.debug(f"Company {company_name} already exists in {city} file")
                            continue
                        
                        # Ensure phone numbers are stored as strings before DataFrame creation
                        if 'phones' in company_data:
                            company_data['phones'] = str(company_data['phones']) if company_data['phones'] else ''
                        
                        # Add company to existing dataframe
                        existing_df = pd.concat([existing_df, pd.DataFrame([company_data])], ignore_index=True)
                        
                        # Save updated file
                        existing_df.to_csv(latest_file, index=False, encoding='utf-8-sig')
                        self.logger.info(f"✅ Added {company_name} to {city} enhanced file: {latest_file.name}")
                        cities_added += 1
                        
                    except Exception as e:
                        self.logger.error(f"Error updating {city} file {latest_file}: {e}")
                        
                else:
                    # No enhanced file exists for this city yet - create a new one
                    self.logger.info(f"🆕 Creating new enhanced file for city: {city}")
                    
                    try:
                        # Generate new filename  
                        from datetime import datetime
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        new_filename = f"NEW_{city}_1_companies_analyzed_{timestamp}.csv"
                        new_file_path = enhanced_dir / new_filename
                        
                        # Ensure phone numbers are stored as strings before DataFrame creation
                        if 'phones' in company_data:
                            company_data['phones'] = str(company_data['phones']) if company_data['phones'] else ''
                        
                        # Create DataFrame with proper structure
                        new_df = pd.DataFrame([company_data])
                        
                        # Save new city file
                        new_df.to_csv(new_file_path, index=False, encoding='utf-8-sig')
                        
                        # Update statistics
                        self.stats['new_city_files_created'] += 1
                        cities_added += 1
                        
                        company_name = company_data['organisationsnamn_bv_ren']
                        self.logger.info(f"✅ Created new {city} file with {company_name}: {new_filename}")
                        
                    except Exception as e:
                        self.logger.error(f"Error creating new city file for {city}: {e}")
                    
            except Exception as e:
                self.logger.error(f"Error processing city {city}: {e}")
        
        # Update statistics
        if cities_added > 0:
            self.stats['total_city_additions'] += cities_added
            self.logger.info(f"📊 Added company to {cities_added} additional city files")
    
    def find_contact_pages(self, base_url: str, soup: BeautifulSoup) -> List[str]:
        """Find potential contact page URLs."""
        contact_pages = []
        
        # Look for contact page links
        contact_keywords = ['kontakt', 'contact', 'kontakta', 'om-oss', 'about']
        
        links = soup.find_all('a', href=True)
        for link in links:
            href = link.get('href', '').lower()
            text = link.get_text().lower()
            
            if any(keyword in href or keyword in text for keyword in contact_keywords):
                full_url = urljoin(base_url, link.get('href'))
                if full_url not in contact_pages:
                    contact_pages.append(full_url)
        
        return contact_pages[:3]  # Limit to 3 contact pages
    
    def scrape_company_website(self, url: str, company_name: str) -> Dict[str, any]:
        """Scrape contact information, service data, and content for AI from company website."""
        data = {
            'emails': [],
            'phones': [],
            'services': {service: False for service in self.service_keywords.keys()},
            'service_areas': [],
            'website_content': '',
            'success': False
        }
        
        try:
            self.respect_rate_limit()
            
            response = self.session.get(url, timeout=8)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract text content from main page
            text_content = soup.get_text()
            
            # Store content for AI processing (start with main page)
            all_content = text_content
            
            # Extract contact information from main page
            emails = self.extract_emails(text_content, url, company_name)
            phones = self.extract_phone_numbers(text_content)
            
            # Look for contact pages
            contact_pages = self.find_contact_pages(url, soup)
            
            # Scrape contact pages for additional info
            for contact_url in contact_pages:
                try:
                    self.respect_rate_limit(0.5)
                    contact_response = self.session.get(contact_url, timeout=5)
                    if contact_response.status_code == 200:
                        contact_soup = BeautifulSoup(contact_response.content, 'html.parser')
                        contact_text = contact_soup.get_text()
                        
                        emails.extend(self.extract_emails(contact_text, contact_url, company_name))
                        phones.extend(self.extract_phone_numbers(contact_text))
                        text_content += ' ' + contact_text
                        all_content += ' ' + contact_text
                        
                        self.logger.debug(f"Scraped contact page: {contact_url}")
                        
                except Exception as e:
                    self.logger.debug(f"Error scraping contact page {contact_url}: {e}")
                    continue
            
            # Remove duplicates and store contact info
            data['emails'] = list(set(emails))
            data['phones'] = list(set(phones))
            
            # Classify services based on all collected text
            data['services'] = self.classify_services(text_content)
            
            # Detect service areas from all collected text
            data['service_areas'] = self.detect_service_areas(text_content)
            
            # Store content for AI processing (limit to reasonable size)
            data['website_content'] = all_content[:15000].strip()
            
            data['success'] = True
            
            pages_scraped = 1 + len(contact_pages)
            service_areas_str = ', '.join(data['service_areas']) if data['service_areas'] else 'none'
            self.logger.info(f"Scraped {url}: {len(data['emails'])} emails, {len(data['phones'])} phones, service areas: {service_areas_str} from {pages_scraped} pages")
            
        except Exception as e:
            self.logger.error(f"Error scraping {url}: {e}")
        
        return data
    
    def generate_ai_summary(self, company_name: str, website_content: str, description: str) -> tuple:
        """
        Generate AI summary for a company using website content and description.
        
        Returns:
            tuple: (summary_text, model_used, content_source)
        """
        if not self.enable_ai_summaries or not self.ai_summarizer:
            return '', '', 'ai_disabled'
        
        # Prepare content for AI summarization
        content_parts = []
        
        if website_content and website_content.strip():
            content_parts.append(f"Webbplatsinnehåll: {website_content}")
        
        if description and description.strip():
            content_parts.append(f"Officiell beskrivning: {description}")
        
        if not content_parts:
            self.stats['ai_summaries_skipped'] += 1
            return '', '', 'no_content'
        
        combined_content = ' '.join(content_parts)
        
        try:
            self.logger.info(f"Generating AI summary for {company_name}")
            
            summary_result = self.ai_summarizer.summarize_business_content(
                company_name=company_name,
                website_content=combined_content
            )
            
            if summary_result.success and summary_result.summary and summary_result.summary.strip():
                self.stats['ai_summaries_generated'] += 1
                content_source = 'website + description' if website_content else 'description_only'
                
                self.logger.info(f"✅ Generated AI summary for {company_name} ({len(summary_result.summary)} chars)")
                return summary_result.summary.strip(), summary_result.model_used, content_source
            else:
                error_msg = summary_result.error_message if not summary_result.success else "empty summary"
                self.logger.warning(f"AI summary failed for {company_name}: {error_msg}")
                self.stats['ai_summaries_failed'] += 1
                return '', '', 'empty_summary'
                
        except Exception as e:
            self.logger.error(f"AI summarization failed for {company_name}: {e}")
            self.stats['ai_summaries_failed'] += 1
            return '', '', 'ai_error'
    
    def analyze_company(self, company_row: pd.Series) -> Dict[str, any]:
        """Analyze a single company's website for contact info and services."""
        company_name = company_row['organisationsnamn_bv_ren']
        website_url = str(company_row.get('website', '')).strip()
        existing_description = str(company_row.get('verksamhetsbeskrivning', ''))
        
        self.logger.info(f"Analyzing: {company_name}")
        
        analysis = {
            'emails': '',
            'phones': '',
            'offers_trädfällning': False,
            'offers_stubbfräsning': False,
            'offers_beskärning': False,
            'offers_häckklippning': False,
            'offers_bortforsling': False,
            'offers_kostnadsfri_offert': False,
            'service_areas': [],
            'business_summary': '',
            'ai_model_used': '',
            'content_source': ''
        }
        
        # First, analyze existing description for services (baseline)
        existing_services = self.classify_services(existing_description)
        for service, found in existing_services.items():
            analysis[f'offers_{service}'] = found
        
        # If there's a valid website URL, scrape it
        if website_url and website_url.startswith('http'):
            self.logger.info(f"Scraping website: {website_url}")
            
            website_data = self.scrape_company_website(website_url, company_name)
            
            if website_data['success']:
                self.stats['websites_scraped'] += 1
                
                # Store contact information
                if website_data['emails']:
                    # FINAL STRICT FILTER: Only allow emails with approved prefixes
                    filtered_final_emails = self.final_email_filter(website_data['emails'])
                    if filtered_final_emails:
                        analysis['emails'] = '; '.join(filtered_final_emails[:3])  # Limit to 3 emails
                        self.stats['emails_found'] += 1
                
                if website_data['phones']:
                    # Ensure phones are strings and join them
                    phone_list = [str(phone) for phone in website_data['phones'][:3]]
                    analysis['phones'] = '; '.join(phone_list)  # Limit to 3 phones
                    self.stats['phones_found'] += 1
                
                # Combine services from description AND website (OR logic)
                for service, found in website_data['services'].items():
                    analysis[f'offers_{service}'] = analysis[f'offers_{service}'] or found
                
                # Store detected service areas
                if website_data['service_areas']:
                    analysis['service_areas'] = website_data['service_areas']
                    self.stats['multi_city_companies'] += 1
                    self.logger.info(f"🌍 Detected service areas for {company_name}: {', '.join(website_data['service_areas'])}")
                
                # Generate AI summary using scraped website content
                if self.enable_ai_summaries:
                    ai_summary, model_used, content_source = self.generate_ai_summary(
                        company_name, 
                        website_data.get('website_content', ''), 
                        existing_description
                    )
                    
                    if ai_summary:
                        analysis['business_summary'] = ai_summary
                        analysis['ai_model_used'] = model_used
                        analysis['content_source'] = content_source
                    
                    # Add this company to other city files if it serves there
                    try:
                        # Create a copy of the company data with analysis results
                        company_data_with_analysis = company_row.copy()
                        for key, value in analysis.items():
                            if key != 'service_areas':  # Don't include service_areas in CSV
                                company_data_with_analysis[key] = value
                        
                        # Filter out the company's home city before adding to other cities
                        # Normalize Swedish characters for proper comparison
                        company_home_city = str(company_row['postort']).upper().strip()
                        company_home_city_normalized = company_home_city.replace('Å', 'A').replace('Ä', 'A').replace('Ö', 'O')
                        
                        additional_cities = [city for city in website_data['service_areas'] 
                                           if city != company_home_city and city != company_home_city_normalized]
                        
                        if additional_cities:
                            self.logger.info(f"🏙️ Adding {company_name} to additional cities (excluding home city {company_home_city}/{company_home_city_normalized}): {', '.join(additional_cities)}")
                            # Add to other city files (excluding home city)
                            self.add_company_to_city_files(company_data_with_analysis, additional_cities)
                        else:
                            self.logger.debug(f"No additional cities found for {company_name} (service areas were same as home city {company_home_city}/{company_home_city_normalized})")
                        
                    except Exception as e:
                        self.logger.error(f"Error adding {company_name} to other city files: {e}")
                
            else:
                self.stats['scraping_failed'] += 1
                self.logger.warning(f"Failed to scrape website for {company_name}")
        else:
            self.stats['no_website_to_scrape'] += 1
            self.logger.info(f"No website to scrape for {company_name}")
            
            # Still try to generate AI summary from description only
            if self.enable_ai_summaries and existing_description:
                ai_summary, model_used, content_source = self.generate_ai_summary(
                    company_name, 
                    '', 
                    existing_description
                )
                
                if ai_summary:
                    analysis['business_summary'] = ai_summary
                    analysis['ai_model_used'] = model_used
                    analysis['content_source'] = content_source
        
        # Count services found
        services_found = sum(1 for key in analysis.keys() if key.startswith('offers_') and analysis[key])
        if services_found > 0:
            self.stats['services_classified'] += 1
        
        self.stats['companies_processed'] += 1
        
        # Remove service_areas from the returned analysis (it's not a CSV column)
        final_analysis = {k: v for k, v in analysis.items() if k != 'service_areas'}
        
        return final_analysis
    
    def analyze_dataset(self, input_file: str) -> pd.DataFrame:
        """Analyze website data for entire dataset."""
        self.logger.info(f"Loading discovered data from {input_file}")
        
        try:
            df = pd.read_csv(input_file, dtype={'phones': str})
            self.logger.info(f"Loaded {len(df)} companies")
        except Exception as e:
            self.logger.error(f"Error loading file: {e}")
            return pd.DataFrame()
        
        # Add analysis columns if they don't exist
        analysis_columns = [
            'emails', 'phones',
            'offers_trädfällning', 'offers_stubbfräsning', 'offers_beskärning', 
            'offers_häckklippning', 'offers_bortforsling', 'offers_kostnadsfri_offert'
        ]
        
        for col in analysis_columns:
            if col not in df.columns:
                if col.startswith('offers_'):
                    df[col] = False
                else:
                    df[col] = ''
        
        # Process each company
        total_companies = len(df)
        for index, row in df.iterrows():
            try:
                analysis = self.analyze_company(row)
                
                # Update dataframe
                for key, value in analysis.items():
                    df.at[index, key] = value
                
                # Progress logging
                if (index + 1) % 5 == 0 or (index + 1) == total_companies:
                    progress = ((index + 1) / total_companies) * 100
                    self.logger.info(f"Progress: {index + 1}/{total_companies} ({progress:.1f}%) - Websites scraped: {self.stats['websites_scraped']}")
                
                # Respectful delay between companies
                self.respect_rate_limit(1.0)
                
            except Exception as e:
                self.logger.error(f"Error analyzing company at index {index}: {e}")
                continue
        
        return df
    
    def export_analyzed_data(self, df: pd.DataFrame, original_filename: str):
        """Export analyzed data to Cities_enhanced directory."""
        if df.empty:
            self.logger.warning("No data to export")
            return
        
        # Create output directory
        base_dir = Path(__file__).parent.parent
        output_dir = base_dir / "data" / "processed" / "Cities_enhanced"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate output filename
        original_name = Path(original_filename).stem
        # Remove existing timestamp patterns to avoid double-timestamping
        original_name = original_name.replace('_discovered', '').split('_20')[0]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{original_name}_analyzed_{timestamp}.csv"
        
        # Ensure phone numbers are stored as strings to prevent .0 suffix
        if 'phones' in df.columns:
            df['phones'] = df['phones'].astype('str').replace('nan', '')
        
        # Export analyzed data
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"Analyzed data exported to {output_file}")
        
        # Export statistics
        stats_file = output_dir / f"{original_name}_analysis_stats_{timestamp}.json"
        
        # Add summary statistics
        summary_stats = {
            **self.stats,
            'scraping_success_rate': f"{(self.stats['websites_scraped'] / max(1, self.stats['websites_scraped'] + self.stats['scraping_failed'])) * 100:.1f}%",
            'total_companies_in_file': len(df),
            'companies_with_emails': len(df[df['emails'].str.len() > 0]),
            'companies_with_phones': len(df[df['phones'].str.len() > 0])
        }
        
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(summary_stats, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Statistics exported to {stats_file}")
        
        # Print summary
        print("\n" + "="*70)
        print("COMPANY WEBSITE ANALYSIS COMPLETE")
        print("="*70)
        print(f"Companies processed: {self.stats['companies_processed']}")
        print(f"Websites scraped successfully: {self.stats['websites_scraped']}")
        print(f"Scraping failed: {self.stats['scraping_failed']}")
        print(f"No website to scrape: {self.stats['no_website_to_scrape']}")
        print(f"Emails found: {self.stats['emails_found']}")
        print(f"Phone numbers found: {self.stats['phones_found']}")
        print(f"Companies with classified services: {self.stats['services_classified']}")
        print(f"Multi-city companies found: {self.stats['multi_city_companies']}")
        print(f"Total additional city entries created: {self.stats['total_city_additions']}")
        print(f"New city files created: {self.stats['new_city_files_created']}")
        
        if self.stats['companies_processed'] > 0:
            success_rate = ((self.stats['companies_processed'] - self.stats['scraping_failed']) / self.stats['companies_processed']) * 100
            print(f"Success rate: {success_rate:.1f}%")
            
            if (self.stats['websites_scraped'] + self.stats['scraping_failed']) > 0:
                scraping_success_rate = (self.stats['websites_scraped'] / (self.stats['websites_scraped'] + self.stats['scraping_failed'])) * 100
                print(f"Website scraping success rate: {scraping_success_rate:.1f}%")
        
        companies_with_contact = len(df[(df['emails'].str.len() > 0) | (df['phones'].str.len() > 0)])
        total_companies = len(df)
        contact_coverage = (companies_with_contact / total_companies) * 100
        print(f"Contact info coverage: {companies_with_contact}/{total_companies} ({contact_coverage:.1f}%)")
        
        # Show AI summarization statistics
        if self.enable_ai_summaries:
            print(f"\nAI Summarization:")
            print(f"  Summaries generated: {self.stats['ai_summaries_generated']}")
            print(f"  Summaries failed: {self.stats['ai_summaries_failed']}")
            print(f"  Summaries skipped: {self.stats['ai_summaries_skipped']}")
            
            companies_with_summaries = len(df[df['business_summary'].str.len() > 0])
            summary_coverage = (companies_with_summaries / total_companies) * 100
            print(f"  Coverage: {companies_with_summaries}/{total_companies} ({summary_coverage:.1f}%)")
        else:
            print(f"\nAI Summarization: Disabled")
        
        # Show service breakdown
        print(f"\nServices found:")
        for service in self.service_keywords.keys():
            service_count = len(df[df[f'offers_{service}'] == True])
            print(f"  {service}: {service_count}")
        
        print(f"\nAnalyzed data saved to: {output_file}")
        print("="*70)


def process_all_discovered(enable_ai_summaries: bool = True):
    """Process all discovered cities from the Cities_discovered directory."""
    analyzer = CompanyWebsiteAnalyzer(enable_ai_summaries=enable_ai_summaries)
    
    # Set up paths
    base_dir = Path(__file__).parent.parent
    discovered_dir = base_dir / "data" / "processed" / "Cities_discovered"
    
    if not discovered_dir.exists():
        print(f"Error: Cities_discovered directory not found at {discovered_dir}")
        print("Run discover_company_websites.py first to generate discovered data.")
        return
    
    # Find all CSV files
    csv_files = list(discovered_dir.glob("*_discovered_*.csv"))
    if not csv_files:
        print(f"No discovered CSV files found in {discovered_dir}")
        return
    
    print(f"Found {len(csv_files)} discovered cities to analyze")
    
    processed = 0
    failed = 0
    
    for i, csv_file in enumerate(csv_files, 1):
        try:
            print(f"\n{'='*70}")
            print(f"Analyzing {i}/{len(csv_files)}: {csv_file.name}")
            print(f"{'='*70}")
            
            # Analyze the dataset
            analyzed_df = analyzer.analyze_dataset(str(csv_file))
            
            if not analyzed_df.empty:
                # Export results
                analyzer.export_analyzed_data(analyzed_df, str(csv_file))
                processed += 1
                print(f"✅ Successfully analyzed {csv_file.name}")
            else:
                print(f"⚠️ No data processed for {csv_file.name}")
                failed += 1
            
        except KeyboardInterrupt:
            print(f"\n❌ Analysis interrupted by user at {csv_file.name}")
            break
        except Exception as e:
            print(f"❌ Failed to analyze {csv_file.name}: {e}")
            failed += 1
            continue
    
    print(f"\n{'='*70}")
    print("BATCH WEBSITE ANALYSIS COMPLETE")
    print(f"{'='*70}")
    print(f"Total files: {len(csv_files)}")
    print(f"Successfully processed: {processed}")
    print(f"Failed: {failed}")
    print(f"{'='*70}")


def process_all_curated(enable_ai_summaries: bool = True):
    """Process all curated cities from the Cities_curated directory."""
    analyzer = CompanyWebsiteAnalyzer(enable_ai_summaries=enable_ai_summaries)
    
    # Set up paths
    base_dir = Path(__file__).parent.parent
    curated_dir = base_dir / "data" / "processed" / "Cities_curated"
    
    if not curated_dir.exists():
        print(f"Error: Cities_curated directory not found at {curated_dir}")
        print("Create the Cities_curated directory and place manually curated CSV files there.")
        return
    
    # Find all CSV files
    csv_files = list(curated_dir.glob("*.csv"))
    if not csv_files:
        print(f"No curated CSV files found in {curated_dir}")
        return
    
    print(f"Found {len(csv_files)} curated cities to analyze")
    
    processed = 0
    failed = 0
    
    for i, csv_file in enumerate(csv_files, 1):
        try:
            print(f"\n{'='*70}")
            print(f"Analyzing {i}/{len(csv_files)}: {csv_file.name}")
            print(f"{'='*70}")
            
            # Analyze the dataset
            analyzed_df = analyzer.analyze_dataset(str(csv_file))
            
            if not analyzed_df.empty:
                # Export results
                analyzer.export_analyzed_data(analyzed_df, str(csv_file))
                processed += 1
                print(f"✅ Successfully analyzed {csv_file.name}")
            else:
                print(f"⚠️ No data processed for {csv_file.name}")
                failed += 1
            
        except KeyboardInterrupt:
            print(f"\n❌ Analysis interrupted by user at {csv_file.name}")
            break
        except Exception as e:
            print(f"❌ Failed to analyze {csv_file.name}: {e}")
            failed += 1
            continue
    
    print(f"\n{'='*70}")
    print("BATCH CURATED ANALYSIS COMPLETE")
    print(f"{'='*70}")
    print(f"Total files: {len(csv_files)}")
    print(f"Successfully processed: {processed}")
    print(f"Failed: {failed}")
    print(f"{'='*70}")


def main():
    """Main function."""
    if len(sys.argv) == 1:
        # No arguments - show usage
        print("Usage:")
        print("  python analyze_company_websites.py <input_csv_file>     # Process single file")
        print("  python analyze_company_websites.py --all               # Process all discovered files")
        print("  python analyze_company_websites.py --curated           # Process all curated files")
        print("  python analyze_company_websites.py --no-ai <file>      # Process without AI summaries")
        print("")
        print("Examples:")
        print("  python analyze_company_websites.py data/processed/Cities_discovered/037_SOLNA_8_companies_discovered_20250811_120000.csv")
        print("  python analyze_company_websites.py --all")
        print("  python analyze_company_websites.py --curated")
        print("  python analyze_company_websites.py --no-ai --all")
        print("")
        print("Note: This script now includes AI summarization by default.")
        print("      Use --no-ai to disable AI summaries if Ollama is not available.")
        sys.exit(1)
    
    # Check for AI flag
    enable_ai = True
    args = [arg for arg in sys.argv[1:] if arg != '--no-ai']
    if '--no-ai' in sys.argv:
        enable_ai = False
    
    if len(args) == 1 and args[0] == "--all":
        # Process all discovered cities
        try:
            process_all_discovered(enable_ai_summaries=enable_ai)
        except KeyboardInterrupt:
            print("\nBatch analysis interrupted by user")
        except Exception as e:
            print(f"Batch analysis failed: {e}")
        return
    
    if len(args) == 1 and args[0] == "--curated":
        # Process all curated cities
        try:
            process_all_curated(enable_ai_summaries=enable_ai)
        except KeyboardInterrupt:
            print("\nBatch curated analysis interrupted by user")
        except Exception as e:
            print(f"Batch curated analysis failed: {e}")
        return
    
    if len(args) != 1:
        print("Error: Invalid number of arguments")
        print("Use --help for usage information")
        sys.exit(1)
    
    # Single file processing
    input_file = args[0]
    
    if input_file in ['--help', '-h']:
        print("Usage:")
        print("  python analyze_company_websites.py <input_csv_file>     # Process single discovered file")
        print("  python analyze_company_websites.py --all               # Process all discovered files")
        print("  python analyze_company_websites.py --curated           # Process all curated files")
        print("")
        print("Examples:")
        print("  python analyze_company_websites.py data/processed/Cities_discovered/037_SOLNA_8_companies_discovered_20250811_120000.csv")
        print("  python analyze_company_websites.py --all")
        print("  python analyze_company_websites.py --curated")
        print("")
        print("Note: This script analyzes validated websites.")
        print("      Use --curated for manually curated files or --all for discovered files.")
        return
    
    if not Path(input_file).exists():
        print(f"Error: File {input_file} not found")
        sys.exit(1)
    
    analyzer = CompanyWebsiteAnalyzer(enable_ai_summaries=enable_ai)
    
    try:
        # Analyze the dataset
        analyzed_df = analyzer.analyze_dataset(input_file)
        
        # Export results
        analyzer.export_analyzed_data(analyzed_df, input_file)
        
    except KeyboardInterrupt:
        print("\nWebsite analysis interrupted by user")
    except Exception as e:
        print(f"Website analysis failed: {e}")


if __name__ == "__main__":
    main()