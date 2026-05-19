from py2neo import Graph
import numpy as np
import streamlit as st
import pandas as pd

def cosine_similarity(a, b):
    a, b = np.array(a), np.array(b)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom > 0 else 0.0

def get_defects_by_release(graph, release_id):
    query = """
    MATCH (r:Release {id: $release_id})<-[:PART_OF ]-(d:Defect)
    RETURN d.id AS defect_id
    """
    result = graph.run(query, release_id=release_id).data()
    return result

def get_test_cases_by_defect(graph, defect_id):
    query = """
    MATCH (d:Defect {id: $defect_id})-[:ISSUE_RELATED_TO]->(tc:TestCase)
    RETURN tc.id AS test_case_id, tc.description AS test_case_description, tc.embedding AS embedding
    """
    result = graph.run(query, defect_id=defect_id).data()
    return result
  
def get_similar_test_cases(graph, test_case_id, embedding, threshold=0.9):
    query = """
    MATCH (tc:TestCase)
    WHERE tc.id <> $test_case_id
    RETURN tc.id AS test_case_id, tc.description AS test_case_description, tc.embedding AS embedding
    """
    result = graph.run(query, test_case_id=test_case_id).data()
    matches = []
    for record in result:
        sim = cosine_similarity(embedding, record['embedding'])
        if sim > threshold:
            matches.append({
                'test_case_id': record['test_case_id'],
                'test_case_description': record['test_case_description'],
                'similarity': sim
            })
    matches.sort(key=lambda x: x['similarity'], reverse=True)
    return matches

def process_defect_fixes(graph, release_id):
    defects = get_defects_by_release(graph, release_id)
    print("defects")
    #print(defects)
    defectfixcount=len(defects)
    print("defectfixcount")
    print(defectfixcount)
    final_array = []

    for defect in defects:
        defect_id = defect['defect_id']
        print("defect_id")
        #print(defect_id)
        test_cases = get_test_cases_by_defect(graph, defect_id)
        print("nof of test cases")
        print(len(test_cases))

        for test_case in test_cases:
            test_case_id = test_case['test_case_id']
            description = test_case['test_case_description']
            embedding = test_case['embedding']
            
            # Add direct test case to final array
            final_array.append({
                'defect_id': defect_id,
                'TestCaseID': test_case_id,
                'category': 'direct',
                'Test Case Description': description
            })

            # Find similar test cases
            similar_test_cases = get_similar_test_cases(graph, test_case_id, embedding)
            print("nof of  indirect test cases")
            print(len(similar_test_cases))

            for similar_test_case in similar_test_cases:
                final_array.append({
                    'defect_id': defect_id,
                    'TestCaseID': similar_test_case['test_case_id'],
                    'category': 'indirect',
                    'Test Case Description': similar_test_case['test_case_description']
                })

    return final_array

def main(release_id):
    graph = Graph("bolt://localhost:7687", auth=("neo4j", "Password"))
    repiartcs_array = process_defect_fixes(graph, release_id)
    return repiartcs_array
    #print(repiartcs_array)
    #dfrepaitcs = pd.DataFrame(repiartcs_array)
    

    #for item in repiartcs_array:
        #print(item)

# Example usage
if __name__ == "__main__":
    release_id = "R_06"
    #main(release_id)
