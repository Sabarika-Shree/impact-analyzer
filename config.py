import os
import json
import streamlit as st
import pandas as pd
from datetime import datetime
from py2neo import Graph
from sentence_transformers import SentenceTransformer, util
import numpy as np

def cosine_similarity(a, b):
    a, b = np.array(a), np.array(b)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0

# Set up Azure OpenAI connection
os.environ["AZURE_CHAT_API_KEY"] = "187b6f1c4f4a4eb7ade2aa75c8aa0c94"
azure_endpoint = "https://794895-textprocessing.openai.azure.com/"
deployment_name = "Neuro-RiskBased-01"
api_version = "2025-01-01-preview"


# Load the sentence transformer model
#model = SentenceTransformer('all-MiniLM-L6-v2')
# Optionally, you can specify a local path if you have the model downloaded

#local cache folder path - use the model bundled in the repo
model = SentenceTransformer(os.path.join(os.path.dirname(__file__), 'saved_models', 'all-MiniLM-L6-v2'))

graph = Graph("bolt://localhost:7687", auth=("neo4j", "Password"))

def get_timestamp():
    return datetime.now().strftime("%d:%H:%M:%S")

def get_user_stories_by_release(release_id):
    query = """
    MATCH (r:Release {id: $release_id})-[:PART_OF]-(us:UserStory)
    RETURN us.id AS user_story_id, us.description AS description
    """
    result = graph.run(query, release_id=release_id).data()
    return result

def load_prompt(file_path):
    with open(file_path, 'r') as file:
        prompt = file.read()
    return prompt

def build_where_clause(keywords):
    where_clause = "WHERE "
    conditions = [f"d.resolution =~ '(?i).*{keyword.strip()}.*'" for keyword in keywords]
    where_clause += " OR ".join(conditions)
    return where_clause

def keyword_search(where_clause):
    query = f"""
    MATCH (d:Defect)
    {where_clause}
    RETURN d.id, d.description, d.resolution
    """
    result = graph.run(query).data()
    return result


def Selectconfigtcs(story_id, keyword):
    where_clause = build_where_clause(keyword)
    similar_defects = keyword_search(where_clause)
    
    # Retrieve associated test case IDs for matching defects
    test_cases = []
    for defect_id in similar_defects:
        result = graph.run("MATCH (d:Defect {id: $defect_id})-[:ISSUE_RELATED_TO]->(tc:TestCase) RETURN tc.id AS test_case_id, tc.description AS test_case_desc, d.id as defect_id", defect_id=defect_id['d.id']).data()
        test_cases.extend(result)

    # Prepare the output array
    configtcsselected = []
    for test_case in test_cases:
        configtcsselected.append({
            "defect_id": test_case["defect_id"],
            "test_case_id": test_case["test_case_id"],
            "test_case_description": test_case["test_case_desc"]
        })

    return configtcsselected

# Functions for embedding-based semantic search without using LLM
def create_config_keyword_embeddings(keywords):
    """
    Create embeddings for configuration keywords
    """
    if isinstance(keywords, str):
        keywords = keywords.split(',')
    
    keyword_embeddings = {}
    for keyword in keywords:
        keyword = keyword.strip()
        embedding = model.encode(keyword)
        keyword_embeddings[keyword] = embedding
    
    return keyword_embeddings

def semantic_search_user_stories_via_graph_db(keywords, release_id, threshold=0.65):
    """
    Perform semantic search on user stories using config keyword embeddings without LLM
    Directly querying the Neo4j database using vector similarity search
    """
    # Create embeddings for keywords
    keyword_embeddings = create_config_keyword_embeddings(keywords)
    
    config_related_stories = []
    
    # For each keyword, run a vector similarity search against the user stories in the database
    for keyword, keyword_embedding in keyword_embeddings.items():
        # Convert embedding to list for Neo4j
        embedding_list = keyword_embedding.tolist()
        
        # Query to find user stories similar to the keyword
        query = """
        MATCH (r:Release {id: $release_id})-[:PART_OF]-(us:UserStory)
        RETURN us.id AS user_story_id, us.description AS description, us.embedding AS embedding
        """
        
        all_stories = graph.run(query, release_id=release_id).data()
        results = []
        for s in all_stories:
            sim = cosine_similarity(embedding_list, s['embedding'])
            if sim > threshold:
                results.append({'user_story_id': s['user_story_id'], 'description': s['description'], 'similarity': sim})
        results.sort(key=lambda x: x['similarity'], reverse=True)
        
        # Process results
        for result in results:
            # Check if this story is already in our results
            story_exists = False
            for story in config_related_stories:
                if story['storyid'] == result['user_story_id']:
                    # Update if new similarity is higher
                    if result['similarity'] > story['similarity_score']:
                        story['similarity_score'] = result['similarity']
                        story['matched_keyword'] = keyword
                        story['Reason'] = f'Similar to config keyword: {keyword}'
                    story_exists = True
                    break
            
            if not story_exists:
                config_related_stories.append({
                    'storyid': result['user_story_id'],
                    'ConfigFlag': 'Yes',
                    'Reason': f'Similar to config keyword: {keyword}',
                    'keywords': [keyword],
                    'similarity_score': result['similarity'],
                    'matched_keyword': keyword
                })
    
    # Get all user stories for this release to include those that didn't match
    all_stories_query = """
    MATCH (r:Release {id: $release_id})-[:PART_OF]-(us:UserStory)
    RETURN us.id AS user_story_id, us.description AS description
    """
    
    all_stories = graph.run(all_stories_query, release_id=release_id).data()
    
    # Add stories that didn't match as "No" config flag
    matched_story_ids = [story['storyid'] for story in config_related_stories]
    for story in all_stories:
        if story['user_story_id'] not in matched_story_ids:
            config_related_stories.append({
                'storyid': story['user_story_id'],
                'ConfigFlag': 'No',
                'Reason': 'Not config-related',
                'keywords': [],
                'similarity_score': 0.0
            })
    
    return config_related_stories

def evaluate_user_stories_with_graph_db(release_id, config_keywords, threshold=0.65):
    """
    Evaluate all user stories in a release using graph DB vector search
    """
    # Get config-related stories using graph DB vector search
    config_stories = semantic_search_user_stories_via_graph_db(config_keywords, release_id, threshold)
    
    configtcsfinal = []
    seen_test_cases = set()  # Track unique test cases by TestCaseID
    
    for story in config_stories:
        if story['ConfigFlag'] == 'Yes':
            story_id = story['storyid']
            keywords = story.get('keywords', [])
            
            if isinstance(keywords, list) and len(keywords) == 1:
                keywords = keywords[0].split(',')
            
            configtcs = Selectconfigtcs(story_id, keywords)
            
            for test_case in configtcs:
                # Create a unique key for this test case
                test_case_key = test_case["test_case_id"]
                
                # Only add if we haven't seen this test case before
                if test_case_key not in seen_test_cases:
                    configtcsfinal.append({
                        "user_story_id": story_id,
                        "defect_id": test_case["defect_id"],
                        "TestCaseID": test_case["test_case_id"],
                        "Test Case Description": test_case["test_case_description"],
                        "similarity_score": story["similarity_score"],
                        "matched_keyword": story.get("matched_keyword", "")
                    })
                    seen_test_cases.add(test_case_key)
    
    print(f"Found {len(configtcsfinal)} unique config test cases after removing duplicates")
    return configtcsfinal

def main():
    """
    Main function using graph DB vector search instead of LLM
    """
    release_id = "R_06"
    
    # Define configuration keywords
    config_keywords = [
        "configuration", "setup", "settings", "parameter",
        "system config", "environment", "server configuration",
        "API key", "authentication", "third-party integration",
        "database connection", "network settings"
    ]
    
    config_tcs = evaluate_user_stories_with_graph_db(release_id, config_keywords)
    print("final config TCs", len(config_tcs))
    print(config_tcs)
    
    # if len(config_tcs) > 0:
    #     dfconfigtcs = pd.DataFrame(config_tcs)
    #     st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Config Test Cases - Found using Graph DB Vector Search</b></p>', unsafe_allow_html=True)
    #     configcount = len(config_tcs)
    #     st.sidebar.write(f"Config TCs found via graph DB search: {configcount}")
    #     st.write(dfconfigtcs)
    # else:
    #     st.write("No config-related test cases found via graph DB search.")
    
    return config_tcs

if __name__ == "__main__":
    main()
