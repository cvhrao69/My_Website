#!/bin/bash
# Start the dashboard web server and open in browser
cd "$(dirname "$0")"
echo "Starting dashboard at http://localhost:8080"
xdg-open http://localhost:8080 2>/dev/null &
python3 server.py
