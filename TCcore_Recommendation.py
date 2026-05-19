import os
from py2neo import Graph
# import openai
# from langchain_openai import AzureChatOpenAI
import streamlit as st
import pandas as pd
from datetime import datetime
import re
import json

# Set up connection to Neo4j
graph = Graph("bolt://localhost:7687", auth=("neo4j", "Password"))

# Set up connection to Azure OpenAI - commented out as LLM will not be provided
# os.environ["AZURE_CHAT_API_KEY"] = "187b6f1c4f4a4eb7ade2aa75c8aa0c94"
# azure_endpoint = "https://794895-textprocessing.openai.azure.com/"
# deployment_name = "Neuro-RiskBased-01"
# api_version = "2025-01-01-preview"
# llm = AzureChatOpenAI(
#     azure_endpoint=azure_endpoint,
#     deployment_name=deployment_name,
#     openai_api_version=api_version,
#     openai_api_key=os.getenv("AZURE_CHAT_API_KEY"),
#     temperature=0,
#     max_tokens=1000,
#     max_retries=2
# )

# Function to bulk update priority property
def bulk_update_priority(selected_test_case_ids):
    print("selectedtcscore")
    #print(selected_test_case_ids)
    query = """
    MATCH (tc:TestCase)
    WHERE tc.id IN $selected_test_case_ids
    SET tc.priority = 'High'
    RETURN tc.id, tc.priority
    """
    #print("query")
    #print(query)
    result = graph.run(query, selected_test_case_ids=selected_test_case_ids).data()
    ##print("results")
    #print(result)
    return result


def get_test_case_priority():
    query = """
    MATCH (tc:TestCase)
    RETURN tc.id AS id, tc.description AS description, tc.test_steps AS test_steps, tc.expected_results AS expected_results, tc.priority AS priority
    """
    result = graph.run(query).data()
    #print(result)
    recommendation=[]
    corellmcount = 0
    totaltcs = len(result)
    for test_case in result:
        
        if test_case['priority'] is None or test_case['priority'] == '':
            # Handle the case where priority is None or empty
            corellmcount = corellmcount + 1
            
            # Commenting out LLM code as client will not provide LLM now
            # prompt = f"""
            # Given the following test case details, recommend whether the priority should be high, medium, or low.provide the response as a json array - Key1 Priority , Key2 Reasoning. dont give any other response in any other format and dont include '```json such kind of prefix before json data.... also maintain the same key name what is mentioned here... first letter has to be upper case strictly. 
            # Test Case ID: {test_case['id']}
            # Description: {test_case['description']}
            # Test Steps: {test_case['test_steps']}
            # Expected Results: {test_case['expected_results']}
            # """
            # response = llm.invoke(prompt)
            # print("response")
            # print(response)
            # recommended_priority = response.content.strip()
            # print("recommended_priority")
            # print(recommended_priority)
            # recommended_priority_list = json.loads(recommended_priority)
            # print(recommended_priority_list)
            # for item in recommended_priority_list:
            #     recommendation.append({
            #     'Test Case ID': test_case['id'],
            #     'Description': test_case['description'],
            #     'GenAI-Priority': item['Priority'],
            #     'Reasoning': item['Reasoning']
            #     })
            
            # Adding a placeholder for manual priority assignment
            recommendation.append({
                'Test Case ID': test_case['id'],
                'Description': test_case['description'],
                'GenAI-Priority': 'Not Available (LLM disabled)',
                'Reasoning': 'LLM-based recommendation is disabled'
            })


    dfrecommendation = pd.DataFrame(recommendation)
    
    #print(dfrecommendation)
    st.markdown('<p style="color:blue; font-size:20px;text-align:center"><b> Core/Business Critical - Test Case Tagging (LLM Disabled)</b></p>', unsafe_allow_html=True)
    #st.write("### LLM Recommendation - TestCase to be Tagged Core or Not")
    st.markdown(f"**Total TestCases:** <span style='color:blue'>{totaltcs}</span>", unsafe_allow_html=True)
    st.markdown(f"**Number of TestCases where Priority is not tagged in the input source:** <span style='color:blue'>{corellmcount}</span>", unsafe_allow_html=True)
    st.write(dfrecommendation)
   
# Example usage
#test_case_id = 'TC001'
def main():
   priority = get_test_case_priority()
#print(f"The priority for test case {test_case_id} is: {priority}")
if __name__ == "__main__":
    main()