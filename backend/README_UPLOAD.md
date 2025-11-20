# helper to run process after uploading PDFs
import requests, os
print('Use /upload endpoints to upload PDFs, then call /process to parse and load DB.')
print('Example (curl):')
print("curl -F 'file=@q1.pdf' http://localhost:8000/upload/questions")
print("curl -F 'file=@a1.pdf' http://localhost:8000/upload/answers")
print("curl -X POST http://localhost:8000/process")
