from neo4j import GraphDatabase

#Neo4j connection details
uri = "bolt://localhost:7687"
username = "neo4j"
password = "Password"
failure_rate_threshold  = 0.7
defect_rate_threshold = 1

# Connect to Neo4j
driver = GraphDatabase.driver(uri, auth=(username, password))

def calculate_chronic_score(tx):
    # Retrieve test cases and their associated defects and execution runs
    query = """
    MATCH (tc:TestCase)<-[:ISSUE_RELATED_TO]-(df:Defect)
    RETURN tc.id AS test_case_id, collect({severity: df.severity}) AS defects, tc.status AS status
    """
    result = tx.run(query)
    
    for record in result:
        test_case_id = record["test_case_id"]
        defects = record["defects"]
        status = record["status"]
        print(status)
        
        # Initialize defect severity counts
        high_severity_count = 0
        medium_severity_count = 0
        low_severity_count = 0
        
        # Iterate through defects and count severities
        for defect in defects:
            severity = defect["severity"]
            if severity == "High" or "Critical":
                high_severity_count += 1
            elif severity == "Medium":
                medium_severity_count += 1
            elif severity == "Low":
                low_severity_count += 1
        

        if status is None:
            total_runs = 1 # Default to 1 to avoid division by zero
        else:
             #execution_runs_count = len(status.split(";"))
             status_list = status.split(';')
             fail_count = status_list.count('Fail')
             total_runs = len(status_list)
             failure_rate = (fail_count / total_runs) 
             print(failure_rate)

        
        # Calculate the chronic score
        chronic_score_defcount = (1 * high_severity_count + 0.8 * medium_severity_count + 0.5 * low_severity_count) /  total_runs
        print(chronic_score_defcount)
        chronic_reason = f"Failure rate is - {failure_rate:.2f}, Average High/Critical Defects per Test Run is - {chronic_score_defcount:.2f}"
        print(chronic_reason)
        # Update the chronic property based on the chronic score
        if chronic_score_defcount >= defect_rate_threshold or failure_rate > failure_rate_threshold :
            update_query = """
            MATCH (tc:TestCase {id: $test_case_id})
            SET tc.chronic = 'Yes',tc.chronicreason = $chronic_reason
            """
        else:
            update_query = """
            MATCH (tc:TestCase {id: $test_case_id})
            SET tc.chronic = 'No',tc.chronicreason = $chronic_reason
            """
        tx.run(update_query, test_case_id=test_case_id,chronic_reason=chronic_reason)
    
    print("Chronic score calculation and update completed.")

def main():
    with driver.session() as session:
        session.execute_write(calculate_chronic_score)

if __name__ == "__main__":
    main()
