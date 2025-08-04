# Swedish Arborist Data Pipeline

Ett komplett databearbetningssystem för att filtrera och anrika företagsdata från svenska myndigheter för att skapa en katalog över professionella arborister.

## Översikt

Detta projekt bearbetar företagsdata från två svenska myndigheter:
- **SCB (Statistiska centralbyrån)**: ~1.8M juridiska personer från det centrala företagsregistret
- **Bolagsverket**: ~2.9M organisationer

Systemet bearbetar totalt ~4.7M poster för att producera ~800k-1M aktiva, affärsrelevanta företag inom arboristbranschen.

## Projektstruktur

```
swedish-arborist-data-pipeline/
├── scripts/                    # Python-skript för databearbetning
│   ├── filter_company_data.py  # Huvudskript för datafiltrering
│   ├── ai_summarize_companies.py # AI-driven företagssummering
│   ├── enhance_company_data.py # Dataanrikning med webbsidor
│   ├── company_website_finder.py # Webbsideidentifiering
│   ├── local_ai_summarizer.py  # Lokal AI-summering
│   ├── filter_sni_81300.py     # SNI-kodfiltrering
│   ├── convert_csv_to_json.py  # Datakonvertering för webbplats
│   └── cleanup_outputs.py      # Rensning av utdatafiler
├── data/
│   ├── raw/                    # Rådata från myndigheter
│   │   ├── scb_bulkfil_JE_*.txt
│   │   ├── bolagsverket_bulkfil.txt
│   │   └── bolagsverket.xlsx
│   └── processed/              # Bearbetad data
│       ├── Cities/             # Data per stad
│       ├── filtered_companies_*.csv
│       └── processing_stats_*.json
├── logs/                       # Systemloggar
├── outputs/                    # Genererade utdatafiler
├── requirements.txt            # Python-beroenden
└── README.md                   # Denna fil
```

## Huvudkomponenter

### 1. Datafiltrering (`filter_company_data.py`)

Huvudskript som:
- Laddar data från SCB och Bolagsverket
- Filtrerar aktiva företag med relevanta juridiska former
- Sammanfogar dataset baserat på organisationsnummer
- Skapar slutgiltig, renad dataset

**Relevanta juridiska former:**
- `10`: Enskild näringsidkare
- `31`: Handels-/kommanditbolag
- `41,42,43,49`: Aktiebolag (varianter)
- `51,53,54`: Ekonomiska föreningar

### 2. AI-driven Anrikning (`ai_summarize_companies.py`)

- Identifierar arboristföretag baserat på SNI-koder (81300)
- Genererar AI-drivna företagsbeskrivningar
- Identifierar tjänster (trädfällning, stubbfräsning, etc.)
- Extraherar kontaktinformation

### 3. Webbsideanrikning (`enhance_company_data.py`)

- Söker efter företagars webbsidor
- Skapar Google Maps- och sök-URLs
- Anrikar data med onlineinformation

### 4. Datakonvertering (`convert_csv_to_json.py`)

- Konverterar CSV-data till JSON för webbplatsanvändning
- Skapar stadsindex för navigering
- Optimerar för statisk webbplatsgenerering

## Installation och Användning

### Förutsättningar

```bash
# Skapa virtuell miljö
python -m venv venv

# Aktivera (macOS/Linux)
source venv/bin/activate

# Installera beroenden
pip install -r requirements.txt
```

### Kör Pipeline

```bash
# Huvudfiltrering och bearbetning
python scripts/filter_company_data.py

# AI-summering av arboristföretag
python scripts/ai_summarize_companies.py

# Webbsideanrikning
python scripts/enhance_company_data.py

# Konvertera för webbplats
python scripts/convert_csv_to_json.py
```

## Datakällor och Kodning

### SCB-data
- **Kodning**: latin-1
- **Separator**: Tab (\t)
- **Nyckelkolumner**: PeOrgNr, FtgStat, JEStat, JurForm
- **Organisationsnummer**: 16-prefix + 10-siffrigt orgnummer

### Bolagsverket-data
- **Kodning**: utf-8
- **Separator**: Semikolon (;)
- **Citerade fält**: Ja
- **Nyckelkolumner**: organisationsidentitet, avregistreringsdatum

## Prestanda

- **Förväntad körtid**: 5-15 minuter
- **Minnesanvändning**: Chunked bearbetning (50k poster per chunk)
- **Datareduktion**: ~80-85% (från 4.7M till ~800k-1M poster)

## Utdatafiler

- `filtered_companies_YYYYMMDD_HHMMSS.csv` - Huvudresultat
- `filtered_companies_YYYYMMDD_HHMMSS.json` - JSON-format för API:er
- `processing_stats_YYYYMMDD_HHMMSS.json` - Bearbetningsstatistik
- `Cities/` - Företagsdata per stad
- `company_data_processing.log` - Detaljerad processlogg

## Utvecklingsanteckningar

- Systemet hanterar stora dataset genom pandas chunking
- Organisationsnummerstandardisering är avgörande för sammankoppling
- Omfattande loggning med både fil- och konsolutdata
- Felhantering bevarar dataintegritet genom hela pipeline
- Alla företagsnamn från Bolagsverket rensas från metadatamönster

## Licens

Detta projekt är utvecklat för intern användning och databearbetning av offentliga svenska företagsregister.