@echo off
cd /d D:\AI-QA-AGENT
.\venv\Scripts\python.exe -B -m uvicorn app:app --host 127.0.0.1 --port 8001 > backend-8001.out.log 2> backend-8001.err.log
