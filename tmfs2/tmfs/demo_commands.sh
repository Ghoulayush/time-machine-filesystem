#!/bin/bash
echo "TMFS CLI DEMO - Time Machine File System"
echo "============================================"

echo "Creating demo files..."
echo "Version 1: Initial content" > demo_file.txt
echo "Version 2: Added features" >> demo_file.txt
echo "Version 3: Final version" >> demo_file.txt

echo ""
echo "1. LISTING VERSIONS"
python cli.py list demo_file.txt

echo ""
echo "2. DETAILED VIEW"
python cli.py list demo_file.txt --detailed

echo ""
echo "3. SYSTEM INFO"
python cli.py info

echo ""
echo "4. STORAGE STATS"
python cli.py info --stats

echo ""
echo "5. CLEANUP PREVIEW"
python cli.py cleanup --dry-run

echo ""
echo "6. FILE COMPARISON"
python cli.py diff demo_file.txt

echo ""
echo "DEMO COMPLETE! CLI is ready for backend integration."