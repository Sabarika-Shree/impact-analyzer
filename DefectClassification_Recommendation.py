import os
from py2neo import Graph
# import openai  # Commented out as LLM will not be used
# from langchain_openai import AzureChatOpenAI  # Commented out as LLM will not be used
import streamlit as st
import pandas as pd
from datetime import datetime
import re
import json

# Set up connection to Neo4j
graph = Graph("bolt://localhost:7687", auth=("neo4j", "Password"))

# Set up connection to Azure OpenAI - Commented out as LLM will not be used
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

def get_defect_case_priority():
    query = """
    MATCH (df:Defect)
    RETURN df.id AS id, df.description AS description, df.resolution AS resolution, df.classification AS classification
    """
    result = graph.run(query).data()
    #print(result)
    recommendation=[]
    classllmcount = 0
    totaldfcount = len(result)
    for totaldf in result:
        #print(totaldf['classification'])
        if totaldf['classification'] is None or totaldf['classification'].strip() == '':
           # Handle the case where priority is None or an empty 
            classllmcount = classllmcount + 1 
            print("classllmcount")
            
            # LLM code commented out as LLM will not be used
            # prompt = f"""
            # Given the following defect details, look into the defect resolution only and determine whether the defect should be Functional, Configuration, Environment or Data. It should fall under any of these four category. If not, mention it as Other. Provide the response as a json array - Key1 Classification , Key2 Reasoning. dont give any other response in any other format: also maintain the same key name what is mentioned here... first letter has to be upper case strictly. Classification means what kind of defect it is based on resolution. dont apped anything like ```json before the actual json. strictly only json
            # Defect ID: {totaldf['id']}
            # Description: {totaldf['description']}
            # Resolution: {totaldf['resolution']}
            # """
            # response = llm.invoke(prompt)
            # print("response")
            # print(response)
            # recommended_classification = response.content.strip()
            # print(recommended_classification)
            # recommended_classification_list = json.loads(recommended_classification)
            # print(recommended_classification)
            
            # Placeholder for non-LLM classification (replace with alternative logic if available)
            # For now, adding a default classification
            recommendation.append({
                'Defect ID': {totaldf['id']},
                'GenAI-Classification': "Not Available - LLM disabled",
                'Reasoning': "LLM functionality has been disabled",
                'Defect Description': {totaldf['description']},
            })


    dfrecommendation = pd.DataFrame(recommendation)
    
    #print(dfrecommendation)
    st.markdown('<p style="color:blue; font-size:20px;text-align:center"><b> Defect Classification -  Tagging by GenAI</b></p>', unsafe_allow_html=True)
    #st.write("### LLM Recommendation - TestCase to be Tagged Core or Not")
    st.markdown(f"**Total Defects:** <span style='color:blue'>{totaldfcount}</span>", unsafe_allow_html=True)
    st.markdown(f"**Number of Defects where Classification is not tagged in the input source:** <span style='color:blue'>{classllmcount}</span>", unsafe_allow_html=True)
    st.write(dfrecommendation)
   
# Example usage
#test_case_id = 'TC001'
def main():
   classification = get_defect_case_priority()
#print(f"The priority for test case {test_case_id} is: {priority}")
if __name__ == "__main__":
    main()