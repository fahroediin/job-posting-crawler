#!/bin/bash
# Script pembungkus untuk Cron Job harian di Linux / VPS

# Dapatkan direktori absolut dari script ini
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

# Aktifkan virtual environment jika ada (opsional)
if [ -d "venv" ]; then
    source venv/bin/activate
elif [ -d "../venv" ]; then
    source ../venv/bin/activate
fi

# Jalankan crawler harian
python3 cron_daily.py >> logs/cron_output.log 2>&1
