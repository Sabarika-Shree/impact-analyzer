import csv
import chroniccalc,TCcore_Recommendation,DefectClassification_Recommendation
from sentence_transformers import SentenceTransformer , util
from neo4j import GraphDatabase
import os
import joblib
import streamlit as st
from datetime import datetime

# dotenv to load environment variables from a .env file
from dotenv import load_dotenv
load_dotenv()


# Neo4j connection details
uri = f"bolt://{os.environ.get('NEO4J_HOST')}:{os.environ.get('NEO4J_PORT')}"
username = os.environ.get('NEO4J_USER')
password = os.environ.get('NEO4J_PASSWORD')
print(f"uri: {uri}, username: {username}, password: {password}")

def get_timestamp():
    return datetime.now().strftime("%d:%H:%M:%S")

# Connect to Neo4j
driver = GraphDatabase.driver(uri, auth=(username, password))
# Path to cache the model
#MODEL_CACHE_PATH = 'sentence_bert_model.pkl'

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
    try:
        # First try to load from the saved model path
        saved_model_path = "./saved_models/all-MiniLM-L6-v2"
        original_model_path = "./models/all-MiniLM-L6-v2"
        
        # Check if saved model exists
        if os.path.exists(saved_model_path):
            print(f"Loading model from saved path: {saved_model_path}")
            model = SentenceTransformer(saved_model_path)
            print("Model loaded successfully from saved path")
        else:
            # Fall back to original model
            print(f"Saved model not found. Loading from original path: {original_model_path}")
            model = SentenceTransformer(original_model_path)
            print("Model loaded successfully from original path")
            
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(saved_model_path), exist_ok=True)
            
            # Save the model for future use
            print(f"Saving model to: {saved_model_path}")
            model.save(saved_model_path)
            print("Model saved successfully")
            
        return model
    except Exception as e:
        print(f"Error loading model: {e}")
        raise

# def load_model():
#     model = SentenceTransformer('all-MiniLM-L6-v2')
#     if os.path.exists(MODEL_CACHE_PATH):
#         print("Loading model from cache...")
#         model = joblib.load(MODEL_CACHE_PATH)
#     else:
#         print("Loading model from library...")
#         model = SentenceTransformer('all-MiniLM-L6-v2')
#         print("Saving model to cache for future use...")
#         joblib.dump(model, MODEL_CACHE_PATH)
#     return model

def create_user_story_node(tx, locvar_user_story_id, locvar_description, locvar_acceptance_criteria, locvar_feature_name, locvar_releaseid,model):
    # Combine the text fields for embedding
    combined_text = locvar_description + ' ' + locvar_acceptance_criteria
# Generate embedding using Sentence Transformer
    embedding = model.encode(combined_text).tolist()
    #print(locvar_releaseid)

    query = """
    MERGE (f:Feature {name: $locvar_feature_name})
    ON CREATE SET f.name = $locvar_feature_name
    MERGE (r:Release {id: $locvar_releaseid})
    ON CREATE SET r.id = $locvar_releaseid
    MERGE (us:UserStory {id: $locvar_user_story_id})
    ON CREATE SET us.description = $locvar_description, us.acceptance_criteria = $locvar_acceptance_criteria, us.embedding = $embedding
    MERGE (us)-[:BELONGS_TO]->(f)
    MERGE (us)-[:PART_OF]->(r)
    """

    tx.run(query, locvar_user_story_id=locvar_user_story_id, locvar_description=locvar_description, locvar_acceptance_criteria=locvar_acceptance_criteria, locvar_feature_name=locvar_feature_name, locvar_releaseid=locvar_releaseid, embedding=embedding)



def create_test_case_node(tx, locvar_test_case_id, locvar_test_case_description, locvar_test_steps, locvar_expected_results, locvar_user_story_id, priority,model):
    combined_text = locvar_test_case_description + ' ' + locvar_test_steps + ' ' + locvar_expected_results
# Generate embedding using Sentence Transformer
    embedding = model.encode(combined_text).tolist()
    query = """
    MATCH (us:UserStory {id: $locvar_user_story_id})
    MERGE (tc:TestCase {id: $locvar_test_case_id})
    ON CREATE SET tc.description = $locvar_test_case_description, tc.test_steps = $locvar_test_steps, tc.expected_results = $locvar_expected_results, tc.priority = $priority,tc.embedding=$embedding,tc.chronic='No'
    MERGE (tc)-[:RELATED_TO]->(us)
    """
    tx.run(query, locvar_test_case_id=locvar_test_case_id, locvar_test_case_description=locvar_test_case_description, locvar_test_steps=locvar_test_steps, locvar_expected_results=locvar_expected_results, locvar_user_story_id=locvar_user_story_id, priority=priority,embedding=embedding)


def create_defect_node(tx, model, locvar_defect_id, locvar_defect_description,locvar_defect_resolution, locvar_releaseid,locvar_defect_classification,locvar_test_case_id, locvar_severity, locvar_status):

# Generate embedding using Sentence Transformer
    embedding1 = model.encode(locvar_defect_description).tolist()
    embedding2 = model.encode(locvar_defect_resolution).tolist()
    query = """

    MATCH (tc:TestCase {id: $locvar_test_case_id})
    MERGE (df:Defect {id: $locvar_defect_id})
    ON CREATE SET df.description = $locvar_defect_description, df.resolution=$locvar_defect_resolution,df.classification=$locvar_defect_classification,df.severity = $locvar_severity, df.status = $locvar_status,df.embedding1=$embedding1,df.embedding2=$embedding2
    MERGE (r:Release {id: $locvar_releaseid})
    ON CREATE SET r.id = $locvar_releaseid
    MERGE (df)-[:ISSUE_RELATED_TO]->(tc)
    MERGE (df)-[:PART_OF]->(r)
    """
    tx.run(query, locvar_releaseid=locvar_releaseid,locvar_defect_id=locvar_defect_id, locvar_defect_description=locvar_defect_description, locvar_defect_resolution=locvar_defect_resolution,locvar_defect_classification=locvar_defect_classification, embedding1=embedding1,embedding2=embedding2, locvar_test_case_id=locvar_test_case_id, locvar_severity=locvar_severity, locvar_status=locvar_status)

def append_execution_status_to_test_case(tx, test_case_id, status):
    query = """
    MATCH (tc:TestCase {id: $test_case_id})
    SET tc.status = coalesce(tc.status, "") + CASE WHEN tc.status IS NULL THEN "" ELSE ";" END + $status
    """
    tx.run(query, test_case_id=test_case_id, status=status)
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
    st.markdown('<p style="color:blue; font-size:20px;text-align:center;"><b>Risk Based Testing - KG Modelling</b></p>', unsafe_allow_html=True)
    #st.set_page_config(page_title="RBT", layout="wide")
    st.sidebar.title("Libraries & Models")
    st.sidebar.write("Embedding Model : SentenceTransformer")
    st.sidebar.write("LLM Model : GPT-4o")
    st.sidebar.title(f"Execution Commentry")
    locvar_user_stories_csv_path = "HCM_stories.csv"
    locvar_test_cases_csv_path = "HCM_testcases.csv"
    locvar_defects_csv_path = "HCM_defects.csv"
    execution_runs_csv_path = "HCM_executionruns.csv"

    # Read the user stories CSV file
    with open(locvar_user_stories_csv_path, mode='r') as file:
        locvar_reader = csv.DictReader(file)
        locvar_user_stories = [row for row in locvar_reader]

    # Read the test cases CSV file
    with open(locvar_test_cases_csv_path, encoding='utf-8',errors='replace', mode='r') as file:
        locvar_reader = csv.DictReader(file)
        locvar_test_cases = [row for row in locvar_reader]

    # Read the defects CSV file
    with open(locvar_defects_csv_path, mode='r', encoding='utf-8',errors='replace',) as file:
        locvar_reader = csv.DictReader(file)
        locvar_defects = [row for row in locvar_reader]

    # Read the execution runs CSV file
    with open(execution_runs_csv_path, mode='r', encoding='utf-8',errors='replace',) as file:
        execution_runs_reader = csv.DictReader(file)
        execution_runs = [row for row in execution_runs_reader]
    print("model loading starting")
    st.sidebar.write(f"Loading the Models..Started @ {get_timestamp()}") 
    model = load_model()
    st.sidebar.write(f"Model Loading Ended @ {get_timestamp()}") 
    print("model loading ending")
    # Insert user stories, test cases, and defects into Neo4j
    st.sidebar.write(f"Data Ingestion & Node Creation....Started @ {get_timestamp()}")
    with driver.session() as session:
        
        # Create vector index
                
        for locvar_user_story in locvar_user_stories:
            session.execute_write(
                create_user_story_node,
                locvar_user_story_id=locvar_user_story["User Story ID"].strip(),
                #locvar_summary=locvar_user_story["Summary"].strip(),
                locvar_description=locvar_user_story["Description"].strip(),
                locvar_acceptance_criteria=locvar_user_story["Acceptance Criteria"].strip(),
                locvar_feature_name=locvar_user_story["Feature"].strip(),
                locvar_releaseid=locvar_user_story["Release"].strip(),
                model=model
            )
           

        for locvar_test_case in locvar_test_cases:
            session.execute_write(
                create_test_case_node,
                locvar_test_case_id=locvar_test_case["TestCaseID"].strip(),
                locvar_test_case_description=locvar_test_case["Test Case Description"].strip(),
                locvar_test_steps=locvar_test_case["Test Steps"].strip(),
                locvar_expected_results=locvar_test_case["Expected Results"].strip(),
                locvar_user_story_id=locvar_test_case["linkedUserstories"].strip(),
                priority=locvar_test_case["Priority"].strip(),
                model=model
            )
        
        for locvar_defect in locvar_defects:
            session.execute_write(
                create_defect_node,
                locvar_defect_id=locvar_defect["Defect ID"].strip(),
                locvar_defect_description=locvar_defect["Defect Description"].strip(),
                locvar_test_case_id=locvar_defect["linkedTestCase"].strip(),
                locvar_severity=locvar_defect["Severity"].strip(),
                locvar_status=locvar_defect["Status"].strip(),
                locvar_defect_resolution=locvar_defect["Resolution"].strip(),
                locvar_defect_classification=locvar_defect["Classification"].strip(),
                locvar_releaseid=locvar_defect["Release"].strip(),
                model=model
            )
        
        for execution_run in execution_runs:
            session.execute_write(
                append_execution_status_to_test_case,
                test_case_id=execution_run["Test Case ID"].strip(),
                status=execution_run["Status"].strip()
            )
        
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
       #st.markdown('<h2 class="dataframe">Output Statistics</h2>', unsafe_allow_html=True)
       st.markdown(f'''
        <div class="container">
             <p class="key-value">UserStory Nodes:</p> <p class="value">{locvar_user_story_count} </p> 
         </div>
        ''', unsafe_allow_html=True)
    with col3:
       #st.markdown('<h2 class="dataframe">Output Statistics</h2>', unsafe_allow_html=True)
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

if __name__ == "__main__":
    main()
