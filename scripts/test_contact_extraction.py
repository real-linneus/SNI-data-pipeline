#!/usr/bin/env python3
"""
Test script for improved contact information extraction.
"""

import re
from typing import List

def preprocess_contact_text(text: str) -> str:
    """Preprocess text to separate concatenated contact information."""
    # Replace common concatenation patterns with spaces
    patterns = [
        # telefon + phone number + e-post + email (like "telefon0706-860895e-postcarlgugis@gmail.com")
        (r'(telefon|phone|tel)(\d[\d\s-]*)(e-?post|email|mail)', r'\1 \2 \3 '),
        # phone number directly followed by email
        (r'(\d{6,})(e-?post|email|mail)([a-z])', r'\1 \2 \3'),
        # email directly preceded by phone
        (r'(telefon|phone|tel)(\d[\d\s-]*)([a-z]+@)', r'\1 \2 \3'),
        # Email with website domain concatenated (like "info@domain.seskicka")
        (r'([a-z]+@[a-z0-9.-]+\.(se|nu|com|net|org|info|biz|eu|co))([a-z]+)', r'\1 \3'),
        # Numbers prefixed to emails (like "42info@domain.se")
        (r'(\d+)([a-z]+@)', r'\1 \2'),
        # Common Swedish words stuck to emails
        (r'([a-z]+@[a-z0-9.-]+\.(se|nu|com|net|org|info|biz|eu|co))(skicka|kontakt|mail|meddelande)', r'\1 \3'),
    ]
    
    processed_text = text
    for pattern, replacement in patterns:
        processed_text = re.sub(pattern, replacement, processed_text, flags=re.IGNORECASE)
    
    return processed_text

def extract_emails(text: str) -> List[str]:
    """Extract email addresses from text with improved filtering."""
    # Pre-process text to separate concatenated contact info
    text = preprocess_contact_text(text)
    
    # More specific email pattern that excludes number prefixes and weird suffixes
    email_pattern = r'\b[A-Za-z][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.[A-Za-z]{2,6}\b'
    emails = re.findall(email_pattern, text, re.IGNORECASE)
    
    # Enhanced filtering
    filtered_emails = []
    exclude_patterns = ['noreply', 'no-reply', 'donotreply', 'test', 'example', 'admin@example']
    
    # Common TLDs for Swedish businesses
    valid_tlds = ['.se', '.nu', '.com', '.net', '.org', '.info', '.biz', '.eu', '.co']
    
    for email in emails:
        email_lower = email.lower().strip()
        
        # Skip emails that start with numbers (like "42info@domain.com")
        if re.match(r'^\d+', email_lower):
            continue
        
        # Skip emails that have weird suffixes appended (like "domain.seskicka")
        if re.search(r'\.(se|nu|com|net|org|info|biz|eu|co)[a-z]+$', email_lower):
            # Try to extract the valid part before the suffix
            match = re.search(r'^([A-Za-z][A-Za-z0-9._%+-]*@[A-Za-z0-9.-]+\.(se|nu|com|net|org|info|biz|eu|co))', email_lower)
            if match:
                email_lower = match.group(1)
            else:
                continue
        
        # Ensure email ends with a valid TLD
        if not any(email_lower.endswith(tld) for tld in valid_tlds):
            continue
        
        # Skip obvious invalid emails
        if not any(pattern in email_lower for pattern in exclude_patterns):
            filtered_emails.append(email_lower)
    
    return list(set(filtered_emails))  # Remove duplicates

def extract_phone_numbers(text: str) -> List[str]:
    """Extract Swedish phone numbers from text with improved patterns."""
    # Pre-process text to separate concatenated contact info
    text = preprocess_contact_text(text)
    
    # Enhanced Swedish phone number patterns with more flexible spacing
    patterns = [
        # Full international format with flexible spacing
        r'\+46[\s-]?[1-9]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}',
        # Mobile numbers with very flexible spacing (like "076-022 94 42")
        r'\b0?7[0-9][\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b',
        r'\b0?7[0-9][\s-]?\d{2}[\s-]?\d{2}[\s-]?\d{2}\b',
        # Stockholm area (08) with flexible spacing
        r'\b0?8[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
        # General landline patterns with flexible spacing
        r'\b0[1-9]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
        # Context-aware patterns (after telefon/tel/phone keywords)
        r'(?:telefon|tel|phone|mobil|ring)[\s:]*(\+?46?[\s-]?\d{2,3}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
        r'(?:telefon|tel|phone|mobil|ring)[\s:]*([07]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
        # Href tel: patterns (from HTML links)
        r'tel:([+]?46[\s-]?\d{2,3}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
        r'tel:([07]\d{1,2}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2})',
        # More lenient patterns for edge cases
        r'\b\d{3}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b',
        r'\b\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b'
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
            
        # Clean phone number
        clean_phone = re.sub(r'[^\d+]', '', phone)
        
        # Skip obviously invalid numbers
        if len(clean_phone) < 8 or len(clean_phone) > 15:
            continue
        
        # Normalize format
        if clean_phone.startswith('+46'):
            normalized = '+46' + clean_phone[3:]
        elif clean_phone.startswith('46'):
            normalized = '+46' + clean_phone[2:]
        elif clean_phone.startswith('0'):
            normalized = clean_phone
        else:
            normalized = '0' + clean_phone if len(clean_phone) >= 8 else clean_phone
        
        cleaned_phones.append(normalized)
    
    return list(set(cleaned_phones))  # Remove duplicates

def test_contact_extraction():
    """Test the improved contact extraction functions."""
    
    print("=== Testing Email Extraction ===")
    
    # Test cases for problematic emails
    test_emails = [
        "42info@auroratradvard.seskicka",
        "50info@tradfallarnroos.se", 
        "14patrik@tradfallningochtradgard.com",
        "telefon0706-860895e-postcarlgugis@gmail.com",
        "info@auroratradvard.se",
        "contact@example.com",
        "normal.email@company.se"
    ]
    
    for test_email in test_emails:
        extracted = extract_emails(test_email)
        print(f"Input: '{test_email}' -> Extracted: {extracted}")
    
    print("\n=== Testing Phone Number Extraction ===")
    
    # Test cases for phone numbers
    test_phones = [
        "076-022 94 42",
        "Telefon: 072-1957506", 
        "tel:076-022 94 42",
        "Ring oss på 08-123 45 67",
        "+46 76 022 94 42",
        "0706-860895",
        "telefon0706-860895e-postcarlgugis@gmail.com"
    ]
    
    for test_phone in test_phones:
        extracted = extract_phone_numbers(test_phone)
        print(f"Input: '{test_phone}' -> Extracted: {extracted}")
    
    print("\n=== Testing HTML Content (Aurora Trädvård example) ===")
    
    aurora_html = '''<a href="tel:076-022 94 42">076-022&nbsp;94&nbsp;42</a>'''
    extracted_phones = extract_phone_numbers(aurora_html)
    print(f"Aurora HTML: {extracted_phones}")
    
    aurora_email_html = '''<a href="mailto:info@auroratradvard.se">info@auroratradvard.se</a>'''
    extracted_emails = extract_emails(aurora_email_html)
    print(f"Aurora Email HTML: {extracted_emails}")

if __name__ == "__main__":
    test_contact_extraction()