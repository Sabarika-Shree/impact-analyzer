from py2neo import Graph
import pandas as pd
import numpy as np
import streamlit as st
from datetime import datetime
import config, repair
import os
from pathlib import Path
import dotenv

dotenv.load_dotenv()

# to avoid torch issues
os.environ["STREAMLIT_SERVER_ENABLE_FILE_WATCHER"] = "false"

# Initialize the connection to the Neo4j database using environment variables
neo4j_host = os.environ.get('NEO4J_HOST')
neo4j_port = os.environ.get('NEO4J_PORT')
neo4j_user = os.environ.get('NEO4J_USER')
neo4j_password = os.environ.get('NEO4J_PASSWORD')

graph = Graph(f"bolt://{neo4j_host}:{neo4j_port}", auth=(neo4j_user, neo4j_password))

def get_timestamp():
    return datetime.now().strftime("%d:%H:%M:%S")

def get_timestamp_folder():
    return datetime.now().strftime("%Y%m%d_%H_%M_%S")

def count_test_case_nodes(graph):
    query = """
    MATCH (t:TestCase)
    RETURN COUNT(t) AS testCaseCount
    """
    result = graph.run(query).data()
    if result:
        return result[0]['testCaseCount']
    
def get_user_stories_by_release(release_id):
    query = """
    MATCH (r:Release {id: $release_id})-[:PART_OF]-(us:UserStory)
    RETURN us.id AS user_story_id, us.embedding AS embedding
    """
    result = graph.run(query, release_id=release_id).data()
    return result

def cosine_similarity(a, b):
    a, b = np.array(a), np.array(b)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0

def vector_similarity_search(user_story_id, embedding, threshold=0.8):
    query = """
    MATCH (us:UserStory)
    WHERE us.id <> $user_story_id
    RETURN us.id AS user_story_id, us.embedding AS embedding
    """
    result = graph.run(query, user_story_id=user_story_id).data()
    matches = []
    for record in result:
        sim = cosine_similarity(embedding, record['embedding'])
        if sim > threshold:
            matches.append((record['user_story_id'], sim))
    matches.sort(key=lambda x: x[1], reverse=True)
    return [m[0] for m in matches]

def get_test_cases_by_user_story(user_story_id):
    print("incore")
    #print(user_story_id)
    query = """
    MATCH (us:UserStory {id: $user_story_id})<-[:RELATED_TO]-(tc:TestCase)
    RETURN tc.id AS test_case_id, tc.description AS test_case_description
    """
    result = graph.run(query, user_story_id=user_story_id).data()
    return result

def core(graph):
    query = """
    MATCH (tc:TestCase {priority: 'High'})
    RETURN tc.id AS test_case_id, tc.description AS test_case_description
    """
    result = graph.run(query)
    core = []
        
    for record in result:
        core.append({
                    'TestCaseID': record['test_case_id'],
                    'Test Case Description': record['test_case_description']
                })
    
    return core

def chronic(graph):
    query = """
    MATCH (tc:TestCase {chronic: 'Yes'})
    RETURN tc.id AS test_case_id, tc.description AS test_case_description, tc.chronicreason AS chronicreason
    """
    result = graph.run(query)
    
    chronic = []
    
    for record in result:
        chronic.append({
                    'TestCaseID': record['test_case_id'],
                    'Reason':record['chronicreason'],
                    'Test Case Description': record['test_case_description']
                })
    
    return chronic

def create_results_folder():
    """Create results folder with timestamp subfolder if it doesn't exist"""
    results_dir = Path("results")
    if not results_dir.exists():
        results_dir.mkdir()
    timestamp_folder = results_dir / get_timestamp_folder()
    if not timestamp_folder.exists():
        timestamp_folder.mkdir()
    return timestamp_folder

def save_dataframe_to_csv(df, filename, folder):
    """Save DataFrame to CSV in the specified folder"""
    filepath = folder / filename
    df.to_csv(filepath, index=False)
    return filepath

def main(release_id):
    
    st.markdown('<p style="color:blue; font-size:20px;text-align:center"><b>Risk Based Testing - RCRCRC Analysis Output</b></p>', unsafe_allow_html=True)
    st.sidebar.write("LLM Model : GPT-4o")
    st.sidebar.title(f"Execution Commentry") 
    st.sidebar.write(f"RBT Analysis....Started @ {get_timestamp()}")
    st.sidebar.write(f"**************************")
    
    # Create results folder with timestamp subfolder
    results_dir = create_results_folder()
    timestamp_folder_name = results_dir.name
    
    user_stories = get_user_stories_by_release(release_id)
    # Print the number of user stories
    print(f"Number of User Stories: {len(user_stories)}")
    storycount = len(user_stories)
    #print(user_stories)
    col1, col2 = st.columns(2)

# Input Provided
    with col1:
      st.markdown(f'''
        <div class="container">
            <p class="key-value">Release No:</p> <p class="value">{release_id} </p>  
        </div>
        ''', unsafe_allow_html=True)

# Output Statistics
    with col2:
       #st.markdown('<h2 class="dataframe">Output Statistics</h2>', unsafe_allow_html=True)
       st.markdown(f'''
        <div class="container">
            <p class="key-value">No Of User Stories:</p> <p class="value">{storycount} </p>  
            
        </div>
        ''', unsafe_allow_html=True)
    
    recentindirect = []
    recentdirect = []
    # Track already added test cases to avoid duplicates
    added_indirect_test_cases = set()
    
    for user_story in user_stories:
        embedding = user_story['embedding']
        user_story_id = user_story['user_story_id']
        similar_user_stories = vector_similarity_search(user_story_id, embedding)
        #print(f"User Story ID: {user_story_id}, Similar User Stories: {similar_user_stories}")
        
        for similar_user_story_id in similar_user_stories:
            test_cases = get_test_cases_by_user_story(similar_user_story_id)
            for test_case in test_cases:
                test_case_id = test_case['test_case_id']
                # Only add if we haven't seen this test case ID before
                if test_case_id not in added_indirect_test_cases:
                    recentindirect.append({
                        'User Story ID': user_story_id,
                        'Similar User Story ID': similar_user_story_id,
                        'TestCaseID': test_case_id,
                        'Test Case Description': test_case['test_case_description']
                    })
                    added_indirect_test_cases.add(test_case_id)
    
    # Convert the data to a DataFrame
    #print(recentindirect)
    dfrecentindirect = pd.DataFrame(recentindirect)
    recentindirectcount = len(recentindirect)
    testcasetotal_count = count_test_case_nodes(graph)
    st.sidebar.write(f"Total Historical TCs: {testcasetotal_count}")

    for user_story in user_stories:
            print("inside loop") 
            user_story_id = user_story['user_story_id']
            test_cases = get_test_cases_by_user_story(user_story_id)
            #print(test_cases)
            # Track already added direct test cases to avoid duplicates
            added_direct_test_cases = set()
            for test_case in test_cases:
                test_case_id = test_case['test_case_id']
                # Only add if we haven't seen this test case ID before
                if test_case_id not in added_direct_test_cases:
                    recentdirect.append({
                        'User Story ID': user_story_id,
                        'TestCaseID': test_case_id,
                        'Test Case Description': test_case['test_case_description']
                    })
                    added_direct_test_cases.add(test_case_id)
    
    # Display the DataFrame in Streamlit
    #print(recentdirect) 
    dfrecentdirect = pd.DataFrame(recentdirect)
    recentdirectcount = len(recentdirect)
    st.sidebar.write(f"Recent - Direct TCs: {recentdirectcount}")
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Recent Test Cases - Direct Association with the User Stories</b></p>', unsafe_allow_html=True)
    st.write(dfrecentdirect)
    
    # Save direct test cases
    if not dfrecentdirect.empty:
        save_dataframe_to_csv(dfrecentdirect, f"{release_id}_direct_testcases.csv", results_dir)
    
    st.sidebar.write(f"Recent - Indirect TCs: {recentindirectcount}")
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Recent Test Cases - InDirect Association with the User Stories</b></p>', unsafe_allow_html=True)
    #st.write("Recent Test Cases - InDirect Relationship with the similar user stories")
    st.write(dfrecentindirect)
    
    # Save indirect test cases
    if not dfrecentindirect.empty:
        save_dataframe_to_csv(dfrecentindirect, f"{release_id}_indirect_testcases.csv", results_dir)
     
    coretest_case_ids = core(graph)
    chronictest_case_ids = chronic(graph)

    dfchronic = pd.DataFrame(chronictest_case_ids)
    dfcore = pd.DataFrame(coretest_case_ids)
    corecount = len(coretest_case_ids)
    st.sidebar.write(f"Core TCs: {corecount}")
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Core Test Cases - Critical To Business</b></p>', unsafe_allow_html=True)
    #st.write("### Test Cases - Core To Business")
    st.write(dfcore)
    
    # Save core test cases
    if not dfcore.empty:
        save_dataframe_to_csv(dfcore, f"{release_id}_core_testcases.csv", results_dir)
    
    repairtest_case_ids = repair.main(release_id)
    dfrepair = pd.DataFrame(repairtest_case_ids)
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Repair Test Cases - Defect Fixes and Associated TCs</b></p>', unsafe_allow_html=True)
    repaircount = len(repairtest_case_ids)
    st.sidebar.write(f"Repair TCs: {repaircount}")
    st.write(dfrepair)
    
    # Save repair test cases
    if not dfrepair.empty:
        save_dataframe_to_csv(dfrepair, f"{release_id}_repair_testcases.csv", results_dir)
    
    chroniccount = len(chronictest_case_ids)
    st.sidebar.write(f"Chronic TCs: {chroniccount}")
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Chronic Test Cases - Frequent Failures & high severity defects in the Past</b></p>', unsafe_allow_html=True)
    st.write(dfchronic)
    
    # Save chronic test cases
    if not dfchronic.empty:
        save_dataframe_to_csv(dfchronic, f"{release_id}_chronic_testcases.csv", results_dir)
    
    configtest_case_ids = config.main()
    dfconfig = pd.DataFrame(configtest_case_ids)
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Config Test Cases - Tcs that are Configuration Sensitive</b></p>', unsafe_allow_html=True)
    configcount = len(configtest_case_ids)
    st.sidebar.write(f"Config TCs: {configcount}")
    st.write(dfconfig)
    
    # Save config test cases
    if not dfconfig.empty:
        save_dataframe_to_csv(dfconfig, f"{release_id}_config_testcases.csv", results_dir)

    combined_array = recentindirect + recentdirect + chronictest_case_ids + coretest_case_ids + configtest_case_ids + repairtest_case_ids
   
    # Create a dictionary to store unique test cases by their IDs
    unique_test_cases = {}
    for item in combined_array:
        test_case_id = item['TestCaseID']
        if test_case_id not in unique_test_cases:
            unique_test_cases[test_case_id] = item['TestCaseID'] +'-'+ item['Test Case Description']
            
    # Convert the dictionary values back to a list to get the final array of unique test cases
    final_test_case_array = list(unique_test_cases.values())
    finalcount = len(final_test_case_array)
    print(final_test_case_array)
    
    # Create a properly formatted DataFrame for the final prioritized list
    final_data = [{'Prioritized Test Case': tc} for tc in final_test_case_array]
    dffinalrbttcs = pd.DataFrame(final_data)
    
    st.markdown('<p style="color:blue; font-size:18px;text-align:center"><b>Final Prioritzed Test Case List</b></p>', unsafe_allow_html=True)
    #st.write("### Final Prioritzed Test Case List")
    st.write(dffinalrbttcs)
    
    # Save final prioritized test cases
    if not dffinalrbttcs.empty:
        save_dataframe_to_csv(dffinalrbttcs, f"{release_id}_final_prioritized_testcases.csv", results_dir)
    
    # Inform user where reports are saved
    st.markdown(f'<p style="color:blue; font-size:16px;"><b>All reports are automatically saved in the results/{timestamp_folder_name} folder</b></p>', unsafe_allow_html=True)
    
    st.sidebar.write(f"Tcs - Final Priotization: {finalcount} / Total TCs: {testcasetotal_count}")
    st.sidebar.write(f"**************************")
    st.sidebar.write(f"RBT Analysis....Ended @ {get_timestamp()}")

# Example usage
release_id = "R_06"
main(release_id)
