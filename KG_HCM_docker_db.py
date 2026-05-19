import csv
import chroniccalc, TCcore_Recommendation, DefectClassification_Recommendation
from sentence_transformers import SentenceTransformer, util
from neo4j import GraphDatabase
import os
import joblib
import streamlit as st
from datetime import datetime
import time

# dotenv to load environment variables from a .env file
from dotenv import load_dotenv
load_dotenv()

# Neo4j connection details - Docker-aware configuration
neo4j_host = os.environ.get('NEO4J_HOST', 'neo4j')  # Default to 'neo4j' service name in Docker
neo4j_port = os.environ.get('NEO4J_PORT', '7687')   # Default Neo4j Bolt port
neo4j_user = os.environ.get('NEO4J_USER', 'neo4j')  # Default Neo4j username
neo4j_password = os.environ.get('NEO4J_PASSWORD', 'Password')  # Default password

# Create the connection URI
uri = f"bolt://{neo4j_host}:{neo4j_port}"
print(f"Connecting to Neo4j at: {uri}")

# Max connection retry count
MAX_RETRIES = 10

def get_timestamp():
    return datetime.now().strftime("%d:%H:%M:%S")

def wait_for_neo4j():
    """Wait for Neo4j to become available"""
    st.sidebar.write(f"Waiting for Neo4j connection at {uri}...")
    
    driver = None
    for attempt in range(MAX_RETRIES):
        try:
            driver = GraphDatabase.driver(uri, auth=(neo4j_user, neo4j_password))
            # Test the connection
            with driver.session() as session:
                session.run("RETURN 1")
            st.sidebar.write(f"Successfully connected to Neo4j at {uri}")
            return driver
        except Exception as e:
            st.sidebar.write(f"Attempt {attempt+1}/{MAX_RETRIES}: Neo4j not ready yet: {str(e)}")
            if attempt < MAX_RETRIES - 1:
                st.sidebar.write("Retrying in 5 seconds...")
                time.sleep(5)
            else:
                st.sidebar.write("Max retries reached. Cannot connect to Neo4j.")
                raise

# Path to cache the model
MODEL_CACHE_PATH = 'sentence_bert_model.pkl'

# Define CSS styles
st.markdown("""
    <style>
        .container {
        display: flex;
        flex-direction: column;
        align-items: center;
        }
        .key-value {
        font-weight: bold;
        }
        .value {
        color: blue;
        }
    </style>
""", unsafe_allow_html=True)
            
def load_model():
    if os.path.exists(MODEL_CACHE_PATH):
        print("Loading model from cache...")
        model = joblib.load(MODEL_CACHE_PATH)
    else:
        # Force offline mode to use only local cached models
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        os.environ['HF_HUB_OFFLINE'] = '1'
        
        # Resolve local model path (prefer saved_models, fall back to models directory)
        local_model_path = os.path.join(os.path.dirname(__file__), 'saved_models', 'all-MiniLM-L6-v2')
        if not os.path.exists(local_model_path):
            local_model_path = os.path.join(os.path.dirname(__file__), 'models', 'all-MiniLM-L6-v2')
        
        # Load model from local path
        model = SentenceTransformer(local_model_path)
        
        # Cache the model for future use
        joblib.dump(model, MODEL_CACHE_PATH)
    return model

def batch_create_user_story_nodes(tx, rows):
    query = """
    UNWIND $rows AS row
    MERGE (f:Feature {name: row.feature})
    MERGE (r:Release {id: row.release})
    MERGE (us:UserStory {id: row.id})
    ON CREATE SET us.description = row.description,
                  us.acceptance_criteria = row.acceptance_criteria,
                  us.embedding = row.embedding
    MERGE (us)-[:BELONGS_TO]->(f)
    MERGE (us)-[:PART_OF]->(r)
    """
    tx.run(query, rows=rows)

def batch_create_test_case_nodes(tx, rows):
    query = """
    UNWIND $rows AS row
    MATCH (us:UserStory {id: row.user_story_id})
    MERGE (tc:TestCase {id: row.id})
    ON CREATE SET tc.description = row.description,
                  tc.test_steps = row.test_steps,
                  tc.expected_results = row.expected_results,
                  tc.priority = row.priority,
                  tc.embedding = row.embedding,
                  tc.chronic = 'No'
    MERGE (tc)-[:RELATED_TO]->(us)
    """
    tx.run(query, rows=rows)

def batch_create_defect_nodes(tx, rows):
    query = """
    UNWIND $rows AS row
    MATCH (tc:TestCase {id: row.test_case_id})
    MERGE (df:Defect {id: row.id})
    ON CREATE SET df.description = row.description,
                  df.resolution = row.resolution,
                  df.classification = row.classification,
                  df.severity = row.severity,
                  df.status = row.status,
                  df.embedding1 = row.embedding1,
                  df.embedding2 = row.embedding2
    MERGE (r:Release {id: row.release})
    MERGE (df)-[:ISSUE_RELATED_TO]->(tc)
    MERGE (df)-[:PART_OF]->(r)
    """
    tx.run(query, rows=rows)

def batch_append_execution_status(tx, rows):
    query = """
    UNWIND $rows AS row
    MATCH (tc:TestCase {id: row.test_case_id})
    SET tc.status = coalesce(tc.status, "") + CASE WHEN tc.status IS NULL THEN "" ELSE ";" END + row.status
    """
    tx.run(query, rows=rows)

def create_vector_indexes(tx):
    queries = [
        """
        CREATE INDEX userStory_embeddings IF NOT EXISTS FOR (n:UserStory) ON (n.embedding) 
        """,
        """
        CREATE INDEX testCase_embeddings IF NOT EXISTS FOR (n:TestCase) ON (n.embedding) 
        """,
        """
        CREATE INDEX defect_embeddings IF NOT EXISTS FOR (n:Defect) ON (n.embedding2)
        """
    ]
    
    for query in queries:
        tx.run(query)

def count_nodes(tx, locvar_label):
    query = f"MATCH (n:{locvar_label}) RETURN count(n) AS count"
    result = tx.run(query)
    return result.single()["count"]

def main():
    # Paths to the CSV files
    st.markdown('<p style="color:blue; font-size:20px;text-align:center;"><b>Risk Based Testing - KG Modelling (Docker Neo4j)</b></p>', unsafe_allow_html=True)
    st.sidebar.title("Libraries & Models")
    st.sidebar.write("Embedding Model : SentenceTransformer")
    st.sidebar.write("LLM Model : GPT-4o")
    st.sidebar.title(f"Execution Commentary")
    
    locvar_user_stories_csv_path = "HCM_stories.csv"
    locvar_test_cases_csv_path = "HCM_testcases.csv"
    locvar_defects_csv_path = "HCM_defects.csv"
    execution_runs_csv_path = "HCM_executionruns.csv"

    # Read the user stories CSV file
    with open(locvar_user_stories_csv_path, mode='r') as file:
        locvar_reader = csv.DictReader(file)
        locvar_user_stories = [row for row in locvar_reader]

    # Read the test cases CSV file
    with open(locvar_test_cases_csv_path, encoding='utf-8', errors='replace', mode='r') as file:
        locvar_reader = csv.DictReader(file)
        locvar_test_cases = [row for row in locvar_reader]

    # Read the defects CSV file
    with open(locvar_defects_csv_path, mode='r', encoding='utf-8', errors='replace') as file:
        locvar_reader = csv.DictReader(file)
        locvar_defects = [row for row in locvar_reader]

    # Read the execution runs CSV file
    with open(execution_runs_csv_path, mode='r', encoding='utf-8', errors='replace') as file:
        execution_runs_reader = csv.DictReader(file)
        execution_runs = [row for row in execution_runs_reader]
    
    # Wait for Neo4j to be ready and get driver
    try:
        driver = wait_for_neo4j()
    except Exception as e:
        st.error(f"Failed to connect to Neo4j: {str(e)}")
        st.error("Please make sure the Neo4j Docker container is running and properly configured.")
        return

    print("Model loading starting")
    st.sidebar.write(f"Loading the Models..Started @ {get_timestamp()}") 
    model = load_model()
    st.sidebar.write(f"Model Loading Ended @ {get_timestamp()}") 
    print("Model loading ending")

    BATCH_SIZE = 256

    # --- Pre-encode User Story embeddings in batch ---
    st.sidebar.write(f"Encoding User Story embeddings @ {get_timestamp()}")
    us_texts = [r["Description"].strip() + ' ' + r["Acceptance Criteria"].strip() for r in locvar_user_stories]
    us_embeddings = model.encode(us_texts, batch_size=BATCH_SIZE, show_progress_bar=False)

    # --- Pre-encode Test Case embeddings in batch ---
    st.sidebar.write(f"Encoding Test Case embeddings @ {get_timestamp()}")
    tc_texts = [r["Test Case Description"].strip() + ' ' + r["Test Steps"].strip() + ' ' + r["Expected Results"].strip() for r in locvar_test_cases]
    tc_embeddings = model.encode(tc_texts, batch_size=BATCH_SIZE, show_progress_bar=False)

    # --- Pre-encode Defect embeddings in batch ---
    st.sidebar.write(f"Encoding Defect embeddings @ {get_timestamp()}")
    df_desc_texts  = [r["Defect Description"].strip() for r in locvar_defects]
    df_res_texts   = [r["Resolution"].strip() for r in locvar_defects]
    df_embeddings1 = model.encode(df_desc_texts, batch_size=BATCH_SIZE, show_progress_bar=False)
    df_embeddings2 = model.encode(df_res_texts,  batch_size=BATCH_SIZE, show_progress_bar=False)

    # Insert user stories, test cases, and defects into Neo4j
    st.sidebar.write(f"Data Ingestion & Node Creation....Started @ {get_timestamp()}")
    with driver.session() as session:
        # Batch insert user stories
        us_rows = [
            {
                "id": r["User Story ID"].strip(),
                "description": r["Description"].strip(),
                "acceptance_criteria": r["Acceptance Criteria"].strip(),
                "feature": r["Feature"].strip(),
                "release": r["Release"].strip(),
                "embedding": us_embeddings[i].tolist()
            }
            for i, r in enumerate(locvar_user_stories)
        ]
        for i in range(0, len(us_rows), BATCH_SIZE):
            session.execute_write(batch_create_user_story_nodes, us_rows[i:i+BATCH_SIZE])

        # Batch insert test cases
        tc_rows = [
            {
                "id": r["TestCaseID"].strip(),
                "description": r["Test Case Description"].strip(),
                "test_steps": r["Test Steps"].strip(),
                "expected_results": r["Expected Results"].strip(),
                "user_story_id": r["linkedUserstories"].strip(),
                "priority": r["Priority"].strip(),
                "embedding": tc_embeddings[i].tolist()
            }
            for i, r in enumerate(locvar_test_cases)
        ]
        for i in range(0, len(tc_rows), BATCH_SIZE):
            session.execute_write(batch_create_test_case_nodes, tc_rows[i:i+BATCH_SIZE])

        # Batch insert defects
        df_rows = [
            {
                "id": r["Defect ID"].strip(),
                "description": r["Defect Description"].strip(),
                "resolution": r["Resolution"].strip(),
                "classification": r["Classification"].strip(),
                "severity": r["Severity"].strip(),
                "status": r["Status"].strip(),
                "test_case_id": r["linkedTestCase"].strip(),
                "release": r["Release"].strip(),
                "embedding1": df_embeddings1[i].tolist(),
                "embedding2": df_embeddings2[i].tolist()
            }
            for i, r in enumerate(locvar_defects)
        ]
        for i in range(0, len(df_rows), BATCH_SIZE):
            session.execute_write(batch_create_defect_nodes, df_rows[i:i+BATCH_SIZE])

        # Batch insert execution runs
        exec_rows = [
            {"test_case_id": r["Test Case ID"].strip(), "status": r["Status"].strip()}
            for r in execution_runs
        ]
        for i in range(0, len(exec_rows), BATCH_SIZE):
            session.execute_write(batch_append_execution_status, exec_rows[i:i+BATCH_SIZE])
        
        # Create vector indexes
        session.execute_write(create_vector_indexes) 
        st.sidebar.write(f"Data Ingestion & Node Creation....ended @ {get_timestamp()}")
        
        # Get the number of nodes for UserStory, Feature, TestCase, and Defect
        locvar_user_story_count = session.execute_read(count_nodes, "UserStory")
        locvar_feature_count = session.execute_read(count_nodes, "Feature")
        locvar_test_case_count = session.execute_read(count_nodes, "TestCase")
        locvar_defect_count = session.execute_read(count_nodes, "Defect")
        locvar_rel_count = session.execute_read(count_nodes, "Release")

        print(f"Number of UserStory nodes: {locvar_user_story_count}")
        print(f"Number of Feature nodes: {locvar_feature_count}")
        print(f"Number of TestCase nodes: {locvar_test_case_count}")
        print(f"Number of Defect nodes: {locvar_defect_count}")
        print(f"Number of Release nodes: {locvar_rel_count}")  
    
    col1, col2, col3 = st.columns(3)   
    # Input Provided
    with col1:
      st.markdown(f'''
        <div class="container">
            <p class="key-value">Feature Nodes:</p> <p class="value">{locvar_feature_count} </p> 
            <p class="key-value">Release Nodes:</p> <p class="value">{locvar_rel_count} </p> 
        </div>
        ''', unsafe_allow_html=True)

    # Output Statistics
    with col2:
       st.markdown(f'''
        <div class="container">
             <p class="key-value">UserStory Nodes:</p> <p class="value">{locvar_user_story_count} </p> 
         </div>
        ''', unsafe_allow_html=True)
    with col3:
       st.markdown(f'''
        <div class="container">
            <p class="key-value">TestCase Nodes:</p> <p class="value">{locvar_test_case_count} </p> 
            <p class="key-value">Defect Nodes:</p> <p class="value">{locvar_defect_count} </p>  
        </div>
        ''', unsafe_allow_html=True)

    st.sidebar.write(f"Evaluation of TestCases for Chronic Failure Started @ {get_timestamp()}")
    chroniccalc.main()
    st.sidebar.write(f"Evaluation of TestCases for Chronic Failure Ended @ {get_timestamp()}")
    # Commenting out LLM recommendation as client will not provide LLM now
    # st.sidebar.write(f"LLM Recommendation for evaluating the priority of the TestCases Started @ {get_timestamp()}")
    # TCcore_Recommendation.main()
    # st.sidebar.write(f"LLM Recommendation Ended @ {get_timestamp()}")
    # st.sidebar.write(f"LLM Recommendation for Determining the classification of the Defects Started @ {get_timestamp()}")
    # DefectClassification_Recommendation.main()
    # st.sidebar.write(f"LLM Recommendation Ended @ {get_timestamp()}")

    # Close the driver when done
    driver.close()

if __name__ == "__main__":
    main()