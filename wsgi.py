"""
WSGI entry point for production deployment with Gunicorn
"""
import os
from app import create_app, socketio

# Create the Flask app
# The question set and players are chosen on the landing page
app = create_app(debug=False)

if __name__ == "__main__":
    # This is only used for local development
    # In production, Gunicorn will use the 'app' object directly
    port = int(os.environ.get('PORT', 10965))
    socketio.run(app, host='0.0.0.0', port=port, debug=False)
