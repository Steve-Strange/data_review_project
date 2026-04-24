#!/bin/bash
cd /home/admin/workspace/data_review_ui/backend
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
