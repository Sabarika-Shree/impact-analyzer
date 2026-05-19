FROM python:3.10-slim

WORKDIR /app

# Install system dependencies including curl for health check
RUN apt-get update && apt-get install -y curl && apt-get clean

# Copy requirements file
COPY requirements*.txt ./
RUN mv "requirements 1.txt" requirements.txt

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Make the startup script executable
RUN chmod +x start.sh

# Expose port for Streamlit
EXPOSE 8501

# Set environment variables for Neo4j connection
ENV NEO4J_HOST=neo4j
ENV NEO4J_PORT=7687
ENV NEO4J_USER=neo4j
ENV NEO4J_PASSWORD=Password

# Run the startup script
CMD ["./start.sh"]