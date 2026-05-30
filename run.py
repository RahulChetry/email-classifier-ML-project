"""
Entry point for the Email Priority Classifier app.
Run this file to start the server: python run.py
"""
from backend.app import app

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
