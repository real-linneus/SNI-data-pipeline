# Swedish Arborist Data Pipeline

Ett komplett databearbetningssystem för att filtrera, anrika och procestera företagsdata från svenska myndigheter för att skapa en komprehensiv katalog över professionella arborister och trädfällningsföretag.

## Översikt

Detta projekt bearbetar företagsdata från två svenska myndigheter:
- **SCB (Statistiska centralbyrån)**: ~1.8M juridiska personer från det centrala företagsregistret
- **Bolagsverket**: ~2.9M organisationer från företagsregistret

Systemet bearbetar totalt ~4.7M poster genom en 7-stegs pipeline för att producera ~800k-1M aktiva, affärsrelevanta företag, med fokus på arboristbranschen (SNI-kod 81300).

## Pipeline Översikt

### 7-Stegs Databearbetningsprocess

1. **Initial Filtrering** (`filter_company_data.py`) - Filtrerar aktiva företag från SCB och Bolagsverket
2. **SNI-Filtrering** (`filter_sni_81300.py`) - Identifierar arboristföretag (SNI 81300)
3. **Webbsidediscovery** (`discover_company_websites.py`) - Hittar företagswebbsidor
4. **Dataanrikning** (`enhance_company_data.py`) - Extraherar kontaktinfo och tjänster
5. **AI-Summering** (`ai_summarize_companies.py`) - Genererar företagsbeskrivningar
6. **Korsstad-sammanslagning** (`merge_cross_city_data.py`) - Slår samman företag som verkar i flera städer
7. **JSON-Konvertering** (`convert_csv_to_json.py`) - Förbereder data för webbplats

## Projektstruktur

```
swedish-arborist-data-pipeline/
├── scripts/                        # Python-skript för databearbetning
│   ├── filter_company_data.py      # Steg 1: Initial datafiltrering (SCB + Bolagsverket)
│   ├── filter_sni_81300.py         # Steg 2: SNI-kodfiltrering för arborister
│   ├── discover_company_websites.py # Steg 3: Webbsidediscovery
│   ├── enhance_company_data.py     # Steg 4: Kontaktanrikning + geocoding
│   ├── ai_summarize_companies.py   # Steg 5: AI-driven företagssummering
│   ├── merge_cross_city_data.py    # Steg 6: Korsstad-sammanslagning av företag
│   ├── convert_csv_to_json.py      # Steg 7: JSON-konvertering för webbplats
│   ├── analyze_company_websites.py # Hjälpskript: Webbplatsanalys
│   ├── company_website_finder.py   # Hjälpskript: Avancerad webbsökning
│   ├── geocoder.py                 # Modul: Geocoding-funktionalitet
│   ├── local_ai_summarizer.py      # Modul: Ollama AI-integration
│   ├── process_curated_companies.py # Skript: Automatiserad pipeline-körning
│   └── cleanup_outputs.py          # Hjälpskript: Rensning av gamla filer
├── data/
│   ├── raw/                        # Rådata från myndigheter
│   │   ├── scb_bulkfil_JE_*.txt    # SCB juridiska enheter
│   │   ├── bolagsverket_bulkfil.txt # Bolagsverket företagsdata
│   │   └── bolagsverket.xlsx        # Excel-format för manuell kontroll
│   ├── processed/                   # Bearbetad data
│   │   ├── Cities/                  # Företagsdata grupperat per stad (340+ städer)
│   │   │   ├── 001_STOCKHOLM_37_companies_*.csv
│   │   │   ├── 002_UPPSALA_30_companies_*.csv
│   │   │   └── ... (340+ filer)
│   │   ├── Cities_enhanced/         # Anrikad data med kontaktinfo + korsstad-resultat
│   │   │   ├── 001_STOCKHOLM_45_companies_merged_*.csv  # Sammanslagna filer
│   │   │   ├── NEW_GOTEBORG_12_companies_analyzed_*.csv # Korsstad-filer
│   │   │   └── archived_new_files/  # Arkiverade temporära filer
│   │   ├── Cities_ai_summarized/    # AI-summerade företagsbeskrivningar
│   │   ├── arborist_services_*.csv  # Filtrerade arboristföretag
│   │   ├── arborist_services_*.json # JSON-format för API
│   │   ├── filtered_companies_*.csv # Alla filtrerade företag
│   │   └── processing_stats_*.json  # Bearbetningsstatistik
│   └── geocoding_cache.json         # Cache för geocoding-resultat
├── logs/                           # Systemloggar för alla processer
│   ├── company_data_processing.log  # Huvudprocesslogg
│   ├── arborist_services_filter.log # SNI-filtreringslogg
│   ├── geocoding.log               # Geocoding-logg
│   ├── website_discovery.log       # Webbsidediscovery-logg
│   ├── website_analysis.log        # Webbplatsanalyslogg
│   ├── ai_summarization.log        # AI-summeringslogg
│   ├── cross_city_merge.log        # Korsstad-sammanslagningslogg
│   └── curated_processing.log      # Automatiserad pipeline-körning
├── outputs/                        # Genererade utdatafiler (temporära)
├── requirements.txt                # Python-beroenden
└── README.md                       # Denna fil
```

## Huvudkomponenter

### 1. Initial Datafiltrering (`filter_company_data.py`)

**Steg 1 i pipeline**: Grundläggande filtrering av rådata
- Laddar data från SCB och Bolagsverket (chunked processing för stora dataset)
- Filtrerar aktiva företag med relevanta juridiska former
- Sammanfogar dataset baserat på organisationsnummer (standardisering)
- Skapar ren, förenad dataset med ~800k-1M företag

**Relevanta juridiska former:**
- `10`: Enskild näringsidkare
- `31`: Handels-/kommanditbolag
- `41,42,43,49`: Aktiebolag (varianter)
- `51,53,54`: Ekonomiska föreningar

### 2. SNI-Kodfiltrering (`filter_sni_81300.py`)

**Steg 2 i pipeline**: Identifierar arboristföretag
- Filtrerar på SNI-kod 81300 (Landskaps- och trädgårdsskötsel)
- Textbaserad filtrering på arboristnyckelord
- Grupperar företag per postort (rankade efter antal företag)
- Exporterar separata filer för varje stad

### 3. Webbsidediscovery (`discover_company_websites.py`)

**Steg 3 i pipeline**: Hittar företagswebbsidor
- Söker efter företagswebbsidor via Google Search API simulation
- Validerar och rankar webbsideresultat
- Skapar Google Maps-länkar för geografisk referens
- Integrerar geocoding för adresskoordinater

### 4. Dataanrikning (`enhance_company_data.py`)

**Steg 4 i pipeline**: Extraherar detaljerad information
- Webbscraping av företagswebbsidor för kontaktinformation
- Identifierar tjänster baserat på nyckelord (trädfällning, stubbfräsning, etc.)
- Extraherar e-post, telefonnummer och webbsideadresser
- **Geocoding-integration**: Konverterar adresser till exakta koordinater

### 5. AI-Summering (`ai_summarize_companies.py`)

**Steg 5 i pipeline**: Genererar professionella beskrivningar
- Integrerar med lokal Ollama AI (Mistral 7B modell)
- Genererar koncisa, professionella företagsbeskrivningar
- Analys av företagstjänster och specialiseringar
- Förbättrar användarupplevelsen på webbplatsen

### 6. Korsstad-sammanslagning (`merge_cross_city_data.py`)

**Steg 6 i pipeline**: Sammanfogar företag som verkar i flera städer
- Identifierar och samlar NEW_*-filer skapade av webbanalys
- Slår samman korsstad-företag med befintliga stadsfiler
- Undviker dubbletter genom företagsnamn-matchning
- Skapar konsoliderade stadsfiler med alla tjänsteleverantörer
- Arkiverar bearbetade temporära filer för ordning

### 7. JSON-Konvertering (`convert_csv_to_json.py`)

**Steg 7 i pipeline**: Förbereder data för webbplats
- **Smart filprioritet**: merged > ai_summarized > analyzed > enhanced > basic
- Konverterar de bästa CSV-filerna till JSON för Next.js webbplats  
- Skapar stadsindex med uppdaterad företagsstatistik
- Optimerar datastruktur för snabb laddning
- Genererar kompatibel dataformat för React-komponenter

## Stödmoduler

### Geocoding-systemet (`geocoder.py`)

**Avancerat geocoding med fallback-strategier:**
- **Primär**: OpenStreetMap Nominatim (gratis, 1 förfrågan/sekund)
- **Sekundär**: Google Maps Geocoding API (kräver API-nyckel)
- **Caching**: Automatisk cachning för att minimera API-anrop
- **Svenska adresser**: Normaliserad adresshantering för hög precision

### Förbättrad AI-integration (`local_ai_summarizer.py`)

**Optimerad för MacBook Pro 16GB:**
- **Llama 3.1 8B-modell**: Förbättrad kvalitet för svenska företagsbeskrivningar
- **Intelligent innehållsfiltrering**: Automatisk borttagning av cookies, GDPR-text, navigering
- **Förbättrad prompt-teknik**: Förhindrar artefakter som "Baserat på dina instruktioner"
- **Avancerad post-bearbetning**: Rensar bort webbtekniska detaljer automatiskt
- **Batch-bearbetning**: Effektiv bearbetning av stora dataset
- **Robust felhantering**: Automatiska återförsök och failover-strategier

### Förbättrad kontaktinformationsextrahering (`analyze_company_websites.py`)

**Intelligent behandling av sammanhängande kontaktdata:**
- **Text-förbearbetning**: Separerar automatiskt sammankoncadenerande telefon- och e-postadresser
- **Förbättrade regex-mönster**: Kontextmedveten telefonnummer-identifiering med svenska mönster
- **Avancerad filtrering**: Undviker ogiltiga e-postadresser som innehåller telefonnummer
- **Felrobust extraktion**: Hanterar edge-cases som "telefon0706-860895e-postcarlgugis@gmail.com"
- **Normaliserad formatering**: Standardiserad telefonnummer-format (+46/0-prefix hantering)

## Installation och Användning

### Förutsättningar

```bash
# Skapa virtuell miljö
python -m venv venv

# Aktivera (macOS/Linux)
source venv/bin/activate

# Installera beroenden
pip install -r requirements.txt

# För förbättrad AI-summering: Kör automatisk installation
./scripts/setup_improved_ai.sh  # Installerar Ollama + Llama 3.1 8B
```

### Komplett Pipeline-körning

#### Automatiserad körning
```bash
# Kör hela pipeline automatiskt (rekommenderad metod)
python scripts/process_curated_companies.py
```

#### Manuell steg-för-steg körning
```bash
# Steg 1: Initial datafiltrering (SCB + Bolagsverket)
python scripts/filter_company_data.py

# Steg 2: Filtrera arboristföretag (SNI 81300)
python scripts/filter_sni_81300.py

# Steg 3: Upptäck företagswebbsidor
python scripts/discover_company_websites.py data/processed/arborist_services_*.csv

# Steg 4: Anrika data med kontaktinfo och geocoding
python scripts/enhance_company_data.py data/processed/arborist_services_*.csv
# Eller bearbeta alla städer:
python scripts/enhance_company_data.py --all

# Steg 5: AI-summering av företagsbeskrivningar (kräver Ollama)
python scripts/ai_summarize_companies.py --all

# Steg 6: Slå samman korsstad-företag till konsoliderade stadsfiler
python scripts/merge_cross_city_data.py
# Eller förhandsgranska utan ändringar:
python scripts/merge_cross_city_data.py --dry-run

# Steg 7: Konvertera till JSON för webbplats
python scripts/convert_csv_to_json.py                    # Alla tillgängliga städer
python scripts/convert_csv_to_json.py --curated-only     # Endast ursprungliga 331 städer
```

### Specifika användningsfall

#### Bearbeta en enskild stad
```bash
# Anrika data för en specifik stad
python scripts/enhance_company_data.py data/processed/Cities/037_SOLNA_8_companies_20250811_112506.csv

# AI-summering för en stad
python scripts/ai_summarize_companies.py data/processed/Cities_enhanced/037_SOLNA_8_companies_enhanced_20250811_123456.csv
```

#### Geocoding och kontaktdiscovery
```bash
# Endast geocoding (utan webbscraping)
python scripts/enhance_company_data.py --geocode-only data/processed/Cities/Stockholm.csv

# Analysera företagswebbsidor
python scripts/analyze_company_websites.py data/processed/Cities_enhanced/
```

#### Avancerade kommando-alternativ

**Korsstad-sammanslagning (`merge_cross_city_data.py`)**:
```bash
# Förhandsgranska sammanslagning utan att göra ändringar
python scripts/merge_cross_city_data.py --dry-run

# Utför sammanslagning med förbättrad svensk teckenhantering
python scripts/merge_cross_city_data.py

# Testa svenska tecken-matchning (LIDINGÖ ↔ LIDINGO)
python scripts/test_city_matching.py
```

**JSON-konvertering (`convert_csv_to_json.py`)**:
```bash
# Alla tillgängliga städer (standard)
python scripts/convert_csv_to_json.py

# Endast ursprungliga kurerade städer + tillåtna regioner (filtrerar bort okända NEW-städer)
python scripts/convert_csv_to_json.py --curated-only

# Anpassad in- och utdata-katalog
python scripts/convert_csv_to_json.py --input-dir ./data/custom --output-dir ./output

# Verbose loggning för felsökning
python scripts/convert_csv_to_json.py --curated-only --verbose
```

**AI-summering (`ai_summarize_companies.py`)**:
```bash
# Bearbeta alla anrikade städer
python scripts/ai_summarize_companies.py --all

# Bearbeta en specifik stad
python scripts/ai_summarize_companies.py data/processed/Cities_enhanced/Stockholm.csv

# Utan AI (hoppa över summering)
python scripts/analyze_company_websites.py --no-ai
```

**Dataanrikning (`enhance_company_data.py`)**:
```bash
# Bearbeta alla städer med webbscraping + geocoding
python scripts/enhance_company_data.py --all

# Endast geocoding (hoppa över webbscraping)
python scripts/enhance_company_data.py --geocode-only data/processed/Cities/Stockholm.csv

# Anpassade rate limits
python scripts/enhance_company_data.py --delay 5 data/processed/Cities/Stockholm.csv
```

## Datakällor och Kodning

### SCB-data (Statistiska centralbyrån)
- **Filformat**: Tab-separerade värden (.txt)
- **Kodning**: latin-1
- **Separator**: Tab (\t)
- **Storlek**: ~1.8M juridiska personer
- **Nyckelkolumner**: PeOrgNr (12-siffrig), FtgStat, JEStat, JurForm
- **Organisationsnummer**: 16-prefix + 10-siffrigt orgnummer för företag

### Bolagsverket-data
- **Filformat**: Semikolon-separerade värden (.txt)
- **Kodning**: utf-8
- **Separator**: Semikolon (;)
- **Citerade fält**: Ja
- **Storlek**: ~2.9M organisationer
- **Nyckelkolumner**: organisationsidentitet, avregistreringsdatum, postort
- **Organisationsnummer**: 10-siffrigt grundformat

## Enhanced Data Structure

### Rå data → Anrikad data transformation

**Original datastruktur (från myndighetsfiler):**
```
Företagsnamn, Organisationsnummer, Adress, Postort, SNI-kod, Status
```

**Anrikad datastruktur (efter pipeline-bearbetning):**
```json
{
  "name": "Svenska Trädmästarna AB",
  "address": {
    "street": "Drottningholmsvägen 80",
    "postal_code": "11243", 
    "city": "STOCKHOLM"
  },
  "coordinates": {
    "latitude": 59.3293,
    "longitude": 18.0686,
    "has_exact_location": true
  },
  "description": "Original företagsbeskrivning från Bolagsverket",
  "summary": "AI-genererad professionell sammanfattning",
  "services": {
    "trädfällning": true,
    "stubbfräsning": false,
    "beskärning": true,
    "häckklippning": false,
    "kostnadsfri_offert": true
  },
  "contact": {
    "emails": ["info@tradmastarna.se"],
    "phones": ["+46 8 123 456"],
    "website": "https://tradmastarna.se"
  },
  "urls": {
    "google_search": "https://www.google.com/search?q=Svenska+Trädmästarna+Stockholm",
    "google_maps": "https://maps.google.com/?q=59.3293,18.0686"
  },
  "ai_info": {
    "model_used": "mistral:7b",
    "content_source": "website_content"
  }
}
```

### Cities Directory Structure

**340+ städer med företagsdata:**
```
# Grunddata (steg 1-2):
data/processed/Cities/
├── 001_STOCKHOLM_37_companies_20250811_112506.csv    # 37 arborister
├── 002_UPPSALA_30_companies_20250811_112506.csv      # 30 arborister
└── ...

# Anrikad data (steg 3-4):
data/processed/Cities_enhanced/
├── 001_STOCKHOLM_37_companies_analyzed_20250812_111657.csv    # Webbanalys
├── NEW_GOTEBORG_12_companies_analyzed_20250812_111444.csv     # Korsstad-upptäckt
├── NEW_MALMO_5_companies_analyzed_20250812_111914.csv         # Korsstad-upptäckt
└── ...

# Efter sammanslagning (steg 6):
data/processed/Cities_enhanced/
├── 001_STOCKHOLM_45_companies_merged_20250812_185510.csv      # Sammanslaget: 37+8 företag
├── 009_GOTEBORG_28_companies_merged_20250812_185510.csv       # Sammanslaget: 16+12 företag
├── archived_new_files/                                       # Arkiverade temporära filer
│   ├── NEW_GOTEBORG_12_companies_analyzed_20250812_111444.csv
│   └── NEW_MALMO_5_companies_analyzed_20250812_111914.csv
└── ...

# AI-summering (steg 5):
data/processed/Cities_ai_summarized/
├── 001_STOCKHOLM_45_companies_ai_summarized_20250812_134567.csv
└── ...
```

### Korsstad-sammanslagning Process

**Problemet**: Företag som verkar i flera städer skapade separata NEW_*-filer  
**Lösningen**: `merge_cross_city_data.py` konsoliderar dessa till förenade stadsfiler

**Exempel på sammanslagning:**
- **Stockholm**: 37 (ursprungliga) + 8 (korsstad) = 45 företag totalt
- **Göteborg**: 16 (ursprungliga) + 12 (korsstad) = 28 företag totalt  
- **Malmö**: 21 (ursprungliga) + 5 (korsstad) = 26 företag totalt

**Resultat**: Mer kompletta stadslistor med alla tjänsteleverantörer som verkar i området

## Prestanda

### Pipeline-prestanda
- **Total körtid**: 35-130 minuter (beroende på omfattning)
  - Steg 1-2: 5-15 minuter (datafiltrering)
  - Steg 3-4: 15-45 minuter (webbscraping + geocoding)
  - Steg 5: 10-30 minuter (AI-summering)
  - Steg 6: 2-5 minuter (korsstad-sammanslagning)
  - Steg 7: 3-5 minuter (JSON-konvertering)
- **Minnesanvändning**: Chunked bearbetning (50k poster per chunk)
- **Datareduktion**: ~80-85% (från 4.7M till ~800k-1M poster)
- **Arboristfiltrering**: ~1M → ~3,000-5,000 arboristföretag

### Rate Limiting och Respect
- **Geocoding**: 1 förfrågan/sekund (OpenStreetMap Nominatim)
- **Webbscraping**: 2-5 sekunder mellan förfrågningar
- **AI-summering**: Lokal bearbetning (ingen API-begränsning)

## Utdatafiler och Struktur

### Huvudfiler
```
data/processed/
├── filtered_companies_YYYYMMDD_HHMMSS.csv      # Alla filtrerade företag (~800k-1M)
├── filtered_companies_YYYYMMDD_HHMMSS.json     # JSON-format för API:er
├── arborist_services_YYYYMMDD_HHMMSS.csv       # Endast arboristföretag (~3k-5k)
├── arborist_services_YYYYMMDD_HHMMSS.json      # Arborister i JSON-format
├── arborist_services_stats_YYYYMMDD_HHMMSS.json # Statistik och metadata
└── processing_stats_YYYYMMDD_HHMMSS.json       # Detaljerad bearbetningsstatistik
```

### Städer och Enhanced Data
```
Cities/                                          # Grunddata per stad (340+ filer)
├── 001_STOCKHOLM_37_companies_YYYYMMDD_HHMMSS.csv
└── ...

Cities_enhanced/                                # Anrikad + sammanslagna data
├── 001_STOCKHOLM_45_companies_merged_YYYYMMDD_HHMMSS.csv      # Slutgiltig data
├── 009_GOTEBORG_28_companies_merged_YYYYMMDD_HHMMSS.csv       # Slutgiltig data
├── 037_SOLNA_8_companies_analyzed_YYYYMMDD_HHMMSS.csv         # Ej korsstad
├── archived_new_files/                                       # Arkiverade temporära filer
│   ├── NEW_STOCKHOLM_8_companies_analyzed_YYYYMMDD_HHMMSS.csv
│   └── NEW_GOTEBORG_12_companies_analyzed_YYYYMMDD_HHMMSS.csv
└── cross_city_merge_report_YYYYMMDD_HHMMSS.json              # Sammanslagningsrapport

Cities_ai_summarized/                           # Med AI-genererade beskrivningar
├── 001_STOCKHOLM_45_companies_ai_summarized_YYYYMMDD_HHMMSS.csv
└── ...
```

### Webbplatsdata (JSON för Next.js)
```
../../arborist-directory/src/data/website_data/
├── cities_index.json                           # Stadsindex med metadata
├── stockholm.json                              # Företagsdata per stad
├── uppsala.json
└── ... (340+ JSON-filer)
```

### Loggar
```
logs/
├── company_data_processing.log                 # Huvudprocesslogg
├── arborist_services_filter.log               # SNI-filtreringslogg
├── geocoding.log                               # Geocoding-operationer
├── website_discovery.log                      # Webbsidediscovery
├── website_analysis.log                       # Webbplatsanalys
├── ai_summarization.log                       # AI-summering
├── cross_city_merge.log                      # Korsstad-sammanslagning
└── curated_processing.log                     # Automatiserad pipeline-körning
```

## Utvecklingsanteckningar

### Teknisk arkitektur
- **Chunked Processing**: Systemet hanterar stora dataset genom pandas chunking (50k rader/chunk)
- **Organisationsnummer-standardisering**: Avgörande för korrekt sammankoppling mellan SCB och Bolagsverket
- **Robust felhantering**: Bevarar dataintegritet genom hela pipeline med retry-logik
- **Omfattande loggning**: Detaljerad loggning med både fil- och konsolutdata för alla processer

### Databehandling
- **Företagsnamn-rensning**: Alla företagsnamn från Bolagsverket rensas från metadatamönster
- **Geocoding-cache**: Persistent caching av geocoding-resultat för prestanda
- **Service-klassificering**: Automatisk identifiering av arboristtjänster via nyckelordsmatching
- **AI-integration**: Lokal Ollama-integration för svenskspråkiga företagsbeskrivningar

### Prestanda-optimeringar
- **Parallel processing**: Flera processer kan köras parallellt för olika städer
- **Caching-strategier**: Geocoding och webbsideresultat cachas för återanvändning
- **Rate limiting**: Respekterar externa tjänsters begränsningar
- **Incremental processing**: Stöd för att endast bearbeta nya/uppdaterade data

### Säkerhet och etik
- **Respectful scraping**: Följer robots.txt och implementerar lämpliga delays
- **Data privacy**: Endast offentligt tillgänglig företagsinformation används
- **No API keys required**: Pipeline kan köras helt utan externa API-nycklar (förutom Google Maps för geocoding)

## Konfiguration och Miljövariabler

### Optionella miljövariabler
```bash
# Geocoding (Google Maps som fallback)
export GOOGLE_MAPS_API_KEY="your_api_key"

# Ollama server (standard: http://localhost:11434)
export OLLAMA_BASE_URL="http://localhost:11434"

# Rate limiting (standard: 1 sekund för geocoding)
export GEOCODING_DELAY=1

# Webbscraping delay (standard: 3 sekunder)
export SCRAPING_DELAY=3
```

### Loggar och debugging
```bash
# Aktivera debug-loggning
export LOG_LEVEL=DEBUG

# Spara mellanliggande resultat
export SAVE_INTERMEDIATE=true
```

## Support och Underhåll

### Vanliga problem
1. **Geocoding-fel**: Kontrollera internet-anslutning och API-nycklar
2. **AI-summering misslyckas**: Verifiera att Ollama körs och att modellen finns
3. **Minnesfel**: Minska chunk-storlek i skripten för mindre system
4. **Svenska tecken-problem**: 
   - Systemet hanterar nu automatiskt Å/Ä/Ö ↔ A/A/O konvertering
   - Kör `python scripts/test_city_matching.py` för att verifiera teckenhantering
5. **Korsstad-sammanslagning misslyckas**: 
   - Använd `--dry-run` för att förhandsgranska ändringar
   - Kontrollera att både LIDINGÖ och LIDINGO-filer hittas korrekt
6. **För många NEW-städer i JSON-data**:
   - Använd `--curated-only` för att begränsa till ursprungliga städer + regioner
   - Systemet inkluderar automatiskt län som Skåne, Norrbotten, Dalarna
   - Filtrerar bort specifika NEW-städer som inte var ursprungligen kurerade

### Nya kommandoflaggor (v2.0+)

**`merge_cross_city_data.py`**:
- `--dry-run` - Förhandsgranska sammanslagning utan ändringar

**`convert_csv_to_json.py`**:
- `--curated-only` - Endast ursprungliga kurerade städer + svenska regioner (län)
- `--input-dir <dir>` - Anpassad indatakatalog
- `--output-dir <dir>` - Anpassad utdatakatalog  
- `--verbose` / `-v` - Detaljerad loggning

**`ai_summarize_companies.py`**:
- `--all` - Bearbeta alla enheten städer
- `--help` / `-h` - Visa användningshjälp

**`analyze_company_websites.py`**:
- `--no-ai` - Hoppa över AI-summering under webbanalys

### Prestanda-tuning
- **Minne**: Öka chunk-storlek för snabbare bearbetning på system med mer minne
- **CPU**: AI-summering drar nytta av flera CPU-kärnor
- **Disk**: SSD rekommenderas för bästa I/O-prestanda
- **Nätverk**: Stabil internetanslutning krävs för geocoding och webbscraping

## Licens

Detta projekt är utvecklat för bearbetning av offentliga svenska företagsregister. All data kommer från officiella svenska myndigheter (SCB och Bolagsverket) och är offentligt tillgänglig.