#!/usr/bin/env python3
import re

# Test preprocessing on the specific problematic text
test_cases = [
    '073-925 42 45, timbertradfallning@gmail.com eller #timbertradfall',
    '08 - 6240 003',
    'patrik@tradfallningochtradgard.com',
]

# Updated patterns (fixed version)
patterns = [
    (r'(telefon|phone|tel)(\d[\d\s-]*)(e-?post|email|mail)', r'\1 \2 \3 '),
    (r'(\d{6,})(e-?post|email|mail)([a-z])', r'\1 \2 \3'),
    (r'(telefon|phone|tel)(\d[\d\s-]*)([a-z]+@)', r'\1 \2 \3'),
    (r'([a-z]+@[a-z0-9.-]+\.(se|nu|net|org|info|biz|eu))([a-z]+)', r'\1 \3'),  # Fixed: removed .co
]

for original in test_cases:
    print(f'\n=== Testing: {original} ===')
    
    # Test preprocessing
    test_text = original
    for i, (pattern, replacement) in enumerate(patterns):
        before = test_text
        test_text = re.sub(pattern, replacement, test_text, flags=re.IGNORECASE)
        if before != test_text:
            print(f'  Pattern {i+1} changed: "{before}" -> "{test_text}"')
            
    print(f'  Final result: {test_text}')
    
    # Test email extraction
    email_patterns = [r'\b[A-Za-z][A-Za-z0-9._%+-]*@[A-Za-z0-9åäöÅÄÖ.-]+\.[A-Za-z]{2,6}\b']
    for pattern in email_patterns:
        matches = re.findall(pattern, test_text, re.IGNORECASE)
        if matches:
            print(f'  ✓ Email found: {matches}')
    
    # Test phone extraction
    phone_patterns = [
        r'\b08[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
        r'\b08[\s-]+\d{1,3}[\s-]+\d{2,3}[\s-]+\d{2,3}\b',
        r'\b08[\s-]+\d{1,3}[\s-]+\d{1,3}[\s-]+\d{3}\b',  # More flexible for "08 - 6240 003"
        r'\b07[0-9][\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b',
    ]
    for i, pattern in enumerate(phone_patterns):
        matches = re.findall(pattern, test_text, re.IGNORECASE)
        if matches:
            print(f'  ✓ Phone pattern {i+1} found: {matches}')