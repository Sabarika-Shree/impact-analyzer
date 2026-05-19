import os
import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def send_sample_request_to_llm():
    api_key = os.getenv("AZURE_OPENAI_API_KEY")
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")

    url = f"{endpoint}openai/deployments/{deployment}/chat/completions?api-version={api_version}"
    headers = {
        "Content-Type": "application/json",
        "api-key": api_key
    }

    prompt = "You are an expert in software requirements analysis. Provide a summary of the following user story: 'As a user, I want to be able to reset my password so that I can regain access to my account.'"

    data = {
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.0,
        "max_tokens": 100
    }

    try:
        response = requests.post(url, headers=headers, json=data)
        response.raise_for_status()
        result_json = response.json()
        print("LLM Response:", result_json["choices"][0]["message"]["content"])
    except Exception as e:
        print(f"Failed to send request to LLM: {str(e)}")

if __name__ == "__main__":
    send_sample_request_to_llm()