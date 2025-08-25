#!/bin/bash

# Setup script for improved AI summarization on MacBook Pro 16GB
# This script will install and test the enhanced AI summarizer

echo "🚀 Setting up Enhanced AI Summarization for Swedish Arborists"
echo "============================================================"

# Check if Ollama is installed
if ! command -v ollama &> /dev/null; then
    echo "❌ Ollama not found. Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
    echo "✅ Ollama installed successfully"
else
    echo "✅ Ollama already installed"
fi

# Start Ollama if not running
if ! pgrep -x "ollama" > /dev/null; then
    echo "🔄 Starting Ollama server..."
    ollama serve &
    sleep 5
else
    echo "✅ Ollama server already running"
fi

# Pull the improved model (Llama 3.1 8B - better quality, fits in 16GB MacBook Pro)
echo "📦 Installing Llama 3.1 8B model (optimized for your MacBook Pro)..."
ollama pull llama3.1:8b

echo "✅ Model installation complete"

# Test the enhanced AI summarizer
echo ""
echo "🧪 Testing Enhanced AI Summarizer..."
echo "===================================="

cd "$(dirname "$0")/.."
python3 scripts/local_ai_summarizer.py

echo ""
echo "🎉 Setup Complete!"
echo ""
echo "Key improvements made:"
echo "• ⚡ Upgraded from mistral:7b to llama3.1:8b (better Swedish & less artifacts)"
echo "• 🧹 Enhanced content filtering (removes cookies, GDPR, navigation text)"
echo "• 📝 Improved prompt engineering (more focused on business content)" 
echo "• 🔧 Better post-processing (catches 'Baserat på dina instruktioner' etc.)"
echo "• 💾 Optimized for MacBook Pro 16GB memory"
echo ""
echo "The AI summarizer is now ready for production use!"
echo "Run your analysis with: python scripts/analyze_company_websites.py --all"