#!/bin/bash

echo "Starting application..."
echo "Waiting for Neo4j to be ready..."

# Wait for Neo4j to be ready
until curl -s http://$NEO4J_HOST:7474 > /dev/null; do
  echo "Waiting for Neo4j to start..."
  sleep 2
done

echo "Neo4j is ready, running KG_HCM.py"
streamlit run KG_HCM.py &
KG_PID=$!

# Wait for KG_HCM.py to finish
wait $KG_PID

echo "Running rbt_rcrcrc.py"
streamlit run rbt_rcrcrc.py

echo "Application completed"