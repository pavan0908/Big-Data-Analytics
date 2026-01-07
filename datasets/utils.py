import pandas as pd
import json
import os
import re
from django.core.files.storage import default_storage
from django.db import connection, transaction
from django.conf import settings
from .models import Dataset, DatasetColumn

def detect_data_type(series):
    """
    Detect the appropriate data type for a pandas series
    """
    # Check if it's boolean
    if series.dtype == 'bool':
        return 'bool'
    
    # Check if it's numeric
    if pd.api.types.is_numeric_dtype(series):
        if series.dtype.name.startswith('int'):
            return 'int'
        else:
            return 'float'
    
    # Check if it's datetime
    if pd.api.types.is_datetime64_any_dtype(series):
        return 'datetime'
    
    # Try to convert to datetime
    try:
        pd.to_datetime(series.head(100), errors='raise')
        return 'datetime'
    except:
        pass
    
    # Default to string
    return 'str'

def sanitize_column_name(name):
    """
    Sanitize column name to be SQL-safe
    """
    # Replace spaces and special characters with underscores
    name = re.sub(r'[^a-zA-Z0-9_]', '_', str(name))
    # Ensure it starts with a letter
    if name and not name[0].isalpha():
        name = 'col_' + name
    # Ensure it's not empty
    if not name:
        name = 'unnamed_column'
    return name.lower()

def process_uploaded_file(uploaded_file, dataset_name, user):
    """
    Process uploaded file and extract metadata
    """
    file_extension = os.path.splitext(uploaded_file.name)[1].lower()
    
    try:
        # Read the file based on its type
        if file_extension == '.csv':
            df = pd.read_csv(uploaded_file, encoding='utf-8')
        elif file_extension in ['.xlsx', '.xls']:
            df = pd.read_excel(uploaded_file, engine='openpyxl')
        elif file_extension == '.json':
            # Read JSON file
            uploaded_file.seek(0)
            json_data = json.load(uploaded_file)
            
            # Convert to DataFrame
            if isinstance(json_data, list):
                df = pd.DataFrame(json_data)
            elif isinstance(json_data, dict):
                df = pd.DataFrame([json_data])
            else:
                raise ValueError("JSON file must contain an array of objects or a single object")
        else:
            raise ValueError(f"Unsupported file type: {file_extension}")
        
        # Basic validation
        if df.empty:
            raise ValueError("The uploaded file is empty")
        
        if len(df.columns) == 0:
            raise ValueError("No columns found in the file")
        
        # Sanitize column names
        original_columns = df.columns.tolist()
        sanitized_columns = [sanitize_column_name(col) for col in original_columns]
        
        # Check for duplicate column names after sanitization
        seen = set()
        for i, col in enumerate(sanitized_columns):
            if col in seen:
                sanitized_columns[i] = f"{col}_{i}"
            seen.add(sanitized_columns[i])
        
        df.columns = sanitized_columns
        
        # Detect data types
        column_info = []
        for i, col in enumerate(sanitized_columns):
            data_type = detect_data_type(df[col])
            column_info.append({
                'name': col,
                'original_name': original_columns[i],
                'data_type': data_type,
                'order': i
            })
        
        return {
            'dataframe': df,
            'columns': column_info,
            'row_count': len(df),
            'column_count': len(df.columns),
            'file_type': file_extension[1:]  # Remove the dot
        }
        
    except Exception as e:
        raise ValueError(f"Error processing file: {str(e)}")

def save_dataset_file(uploaded_file, dataset_name):
    """
    Save uploaded file to storage and return the path
    """
    # Create a unique filename
    timestamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
    file_extension = os.path.splitext(uploaded_file.name)[1]
    filename = f"{dataset_name}_{timestamp}{file_extension}"
    
    # Save to media directory
    file_path = default_storage.save(
        os.path.join('datasets', filename),
        uploaded_file
    )
    
    return file_path

def create_dynamic_table(dataset, dataframe):
    """
    Create a dynamic table in the database for the dataset
    """
    table_name = dataset.get_table_name()
    
    # Build CREATE TABLE SQL
    column_definitions = []
    
    for column in dataset.columns.all():
        col_name = column.name
        
        # Map our data types to SQL types
        if column.data_type == 'int':
            sql_type = 'INTEGER'
        elif column.data_type == 'float':
            sql_type = 'REAL'
        elif column.data_type == 'bool':
            sql_type = 'BOOLEAN'
        elif column.data_type == 'datetime':
            sql_type = 'TIMESTAMP'
        else:
            sql_type = 'TEXT'
        
        nullable = 'NULL' if column.is_nullable else 'NOT NULL'
        column_definitions.append(f'"{col_name}" {sql_type} {nullable}')
    
    # Add a primary key column, avoiding conflict if a user column named 'id' exists
    existing_cols_lower = [col.name.lower() for col in dataset.columns.all()]
    pk_name = 'id' if 'id' not in existing_cols_lower else 'row_id'
    column_definitions.insert(0, f'{pk_name} INTEGER PRIMARY KEY AUTOINCREMENT')
    
    create_sql = f'''
    CREATE TABLE IF NOT EXISTS "{table_name}" (
        {', '.join(column_definitions)}
    )
    '''
    
    with connection.cursor() as cursor:
        cursor.execute(create_sql)
    
    # Insert data
    insert_data_to_table(table_name, dataframe, dataset.columns.all())

def insert_data_to_table(table_name, dataframe, columns):
    """
    Insert data from dataframe to the dynamic table
    """
    if dataframe.empty:
        return
    
    # Prepare data for insertion
    column_names = [col.name for col in columns]
    placeholders = ', '.join(['?' for _ in column_names])
    
    insert_sql = f'''
    INSERT INTO "{table_name}" ({', '.join(f'"{col}"' for col in column_names)})
    VALUES ({placeholders})
    '''
    
    # Convert dataframe to list of tuples for insertion
    data_to_insert = []
    for _, row in dataframe.iterrows():
        row_data = []
        for col in columns:
            value = row[col.name]
            
            # Handle different data types
            if pd.isna(value):
                row_data.append(None)
            elif col.data_type == 'datetime':
                try:
                    # Convert to datetime if it's not already
                    if not pd.api.types.is_datetime64_any_dtype(pd.Series([value])):
                        value = pd.to_datetime(value)
                    row_data.append(value.strftime('%Y-%m-%d %H:%M:%S') if value else None)
                except:
                    row_data.append(None)
            elif col.data_type == 'bool':
                row_data.append(bool(value) if value is not None else None)
            else:
                row_data.append(value)
        
        data_to_insert.append(tuple(row_data))
    
    # Insert data in batches
    batch_size = 1000
    with connection.cursor() as cursor:
        for i in range(0, len(data_to_insert), batch_size):
            batch = data_to_insert[i:i + batch_size]
            cursor.executemany(insert_sql, batch)

def get_table_data(dataset, limit=1000, offset=0):
    """
    Retrieve data from a dataset's table
    """
    try:
        table_name = dataset.get_table_name()
        
        # Get column names
        column_names = [col.name for col in dataset.columns.all()]
        
        if not column_names:
            return {
                'columns': [],
                'data': [],
                'total_rows': 0
            }
        
        # Build SELECT query - Use string formatting for table/column names, parameters for values
        columns_str = ', '.join(f'"{col}"' for col in column_names)
        
        # Use Django's parameter substitution instead of raw SQL parameters
        from django.db import connection
        
        with connection.cursor() as cursor:
            # Use Django's safe parameter substitution
            cursor.execute(
                f'SELECT {columns_str} FROM "{table_name}" LIMIT %s OFFSET %s',
                [limit, offset]
            )
            columns = [col[0] for col in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
        
        return {
            'columns': columns,
            'data': rows,
            'total_rows': dataset.row_count or 0
        }
        
    except Exception as e:
        return {
            'columns': [],
            'data': [],
            'total_rows': 0,
            'error': str(e)
        }

def translate_database_specific_queries(sql_query):
    """
    Translate database-specific queries to SQLite equivalents
    """
    sql_upper = sql_query.upper().strip()
    
    # Handle DESCRIBE table commands
    if sql_upper.startswith('DESCRIBE ') or sql_upper.startswith('DESC '):
        # Extract table name
        parts = sql_query.strip().split()
        if len(parts) >= 2:
            table_name = parts[1].rstrip(';')
            return f"PRAGMA table_info({table_name});"
    
    # Handle SHOW TABLES command
    if sql_upper.startswith('SHOW TABLES'):
        return "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
    
    # Handle SHOW DATABASES command
    if sql_upper.startswith('SHOW DATABASES'):
        return "SELECT 'main' as database_name;"  # SQLite has one database
    
    # Handle SHOW COLUMNS command
    if sql_upper.startswith('SHOW COLUMNS FROM '):
        parts = sql_query.strip().split()
        if len(parts) >= 4:
            table_name = parts[3].rstrip(';')
            return f"PRAGMA table_info({table_name});"
    
    return sql_query

def execute_sql_query(sql_query, user_datasets=None, limit=1000):
    """
    Execute a user SQL query safely with database-specific translation
    """
    try:
        # Translate database-specific queries
        original_query = sql_query
        sql_query = translate_database_specific_queries(sql_query)
        
        # Basic SQL injection prevention
        dangerous_keywords = [
            'DROP', 'DELETE', 'UPDATE', 'INSERT', 'CREATE', 'ALTER',
            'TRUNCATE', 'GRANT', 'REVOKE', 'EXEC', 'EXECUTE'
        ]
        
        sql_upper = sql_query.upper()
        for keyword in dangerous_keywords:
            if keyword in sql_upper:
                raise ValueError(f"Query contains forbidden keyword: {keyword}")
        
        # Add LIMIT if not present and not a PRAGMA command
        if 'LIMIT' not in sql_upper and not sql_upper.startswith('PRAGMA'):
            sql_query = f"{sql_query.rstrip(';')} LIMIT {limit}"
        
        with connection.cursor() as cursor:
            cursor.execute(sql_query)
            columns = [col[0] for col in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
        
        # If this was a translated query, add a helpful message
        result = {
            'success': True,
            'columns': columns,
            'data': rows,
            'row_count': len(rows)
        }
        
        if original_query != sql_query:
            result['translated_query'] = sql_query
            result['note'] = f"Query translated from '{original_query.strip()}' to SQLite equivalent"
        
        return result
        
    except Exception as e:
        return {
            'success': False,
            'error': str(e)
        }

def drop_dataset_table(dataset):
    """
    Drop the table associated with a dataset
    """
    table_name = dataset.get_table_name()
    
    try:
        with connection.cursor() as cursor:
            cursor.execute(f'DROP TABLE IF EXISTS "{table_name}"')
        return True
    except Exception:
        return False

def create_plotly_chart(table_data, chart_type, x_column, y_column=None):
    """
    Create a Plotly chart from table data
    Returns chart data and layout for frontend rendering
    """
    try:
        import plotly.graph_objects as go
        import plotly.express as px
        import pandas as pd
        import json
        
        # Convert table data to DataFrame
        df = pd.DataFrame(table_data['data'], columns=table_data['columns'])
        
        if df.empty:
            return {
                'success': False,
                'error': 'No data available for visualization'
            }
        
        # Validate columns exist
        if x_column not in df.columns:
            return {
                'success': False,
                'error': f'Column {x_column} not found in dataset'
            }
        
        if y_column and y_column not in df.columns:
            return {
                'success': False,
                'error': f'Column {y_column} not found in dataset'
            }
        
        # Create chart based on type
        fig = None
        
        if chart_type == 'bar':
            if y_column:
                fig = px.bar(df, x=x_column, y=y_column, title=f'{y_column} by {x_column}')
            else:
                # Count frequency
                counts = df[x_column].value_counts()
                fig = px.bar(x=counts.index, y=counts.values, 
                           title=f'Count of {x_column}',
                           labels={'x': x_column, 'y': 'Count'})
        
        elif chart_type == 'line':
            if y_column:
                fig = px.line(df, x=x_column, y=y_column, title=f'{y_column} over {x_column}')
            else:
                return {
                    'success': False,
                    'error': 'Line chart requires both X and Y columns'
                }
        
        elif chart_type == 'scatter':
            if y_column:
                fig = px.scatter(df, x=x_column, y=y_column, title=f'{y_column} vs {x_column}')
            else:
                return {
                    'success': False,
                    'error': 'Scatter plot requires both X and Y columns'
                }
        
        elif chart_type == 'histogram':
            fig = px.histogram(df, x=x_column, title=f'Distribution of {x_column}')
        
        elif chart_type == 'pie':
            counts = df[x_column].value_counts().head(10)  # Limit to top 10
            fig = px.pie(values=counts.values, names=counts.index, 
                        title=f'Distribution of {x_column}')
        
        elif chart_type == 'box':
            if y_column:
                fig = px.box(df, x=x_column, y=y_column, title=f'{y_column} by {x_column}')
            else:
                fig = px.box(df, y=x_column, title=f'Box plot of {x_column}')
        
        elif chart_type == 'heatmap':
            # Create correlation heatmap for numeric columns
            numeric_cols = df.select_dtypes(include=['number']).columns
            if len(numeric_cols) < 2:
                return {
                    'success': False,
                    'error': 'Heatmap requires at least 2 numeric columns'
                }
            corr_matrix = df[numeric_cols].corr()
            fig = px.imshow(corr_matrix, title='Correlation Heatmap',
                          labels=dict(color="Correlation"))
        
        else:
            return {
                'success': False,
                'error': f'Unsupported chart type: {chart_type}'
            }
        
        if fig is None:
            return {
                'success': False,
                'error': 'Failed to create chart'
            }
        
        # Update layout for better appearance and visibility
        fig.update_layout(
            template='plotly_white',
            height=500,  # Increased height for better visibility
            margin=dict(t=80, r=50, b=80, l=80),  # More margin for labels
            font=dict(size=12),  # Better font size
            title=dict(
                font=dict(size=16, color='#2c3e50'),
                x=0.5,  # Center the title
                xanchor='center'
            ),
            plot_bgcolor='rgba(0,0,0,0)',  # Transparent background
            paper_bgcolor='rgba(0,0,0,0)',  # Transparent paper background
            autosize=True  # Make it responsive
        )
        
        # Convert to JSON for frontend rendering
        try:
            chart_data = json.loads(fig.to_json())
        except Exception as json_error:
            return {
                'success': False,
                'error': f'Error converting chart to JSON: {str(json_error)}'
            }
        
        # Store configuration (convert to JSON-serializable format)
        try:
            title = fig.layout.title.text if hasattr(fig.layout, 'title') and fig.layout.title else f'{chart_type} Chart'
        except:
            title = f'{chart_type} Chart'
        
        config = {
            'chart_type': chart_type,
            'x_column': x_column,
            'y_column': y_column,
            'title': title,
            'height': 500,
            'template': 'plotly_white'
        }
        
        return {
            'success': True,
            'chart_data': chart_data,
            'config': config
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Error creating chart: {str(e)}'
        }

def translate_natural_language_to_sql(natural_query, available_datasets):
    """
    Translate natural language query to SQL using Gemini AI
    """
    try:
        from analytics.utils import GeminiAIService
        from django.conf import settings
        
        if not hasattr(settings, 'GEMINI_API_KEY') or not settings.GEMINI_API_KEY:
            return {
                'success': False,
                'error': 'AI service not configured. Please contact administrator.',
                'suggested_sql': None
            }
        
        # Prepare dataset information for context
        dataset_info = []
        for dataset in available_datasets:
            columns = list(dataset.columns.values('name', 'data_type'))
            dataset_info.append({
                'table_name': dataset.get_table_name(),
                'dataset_name': dataset.name,
                'columns': columns,
                'row_count': dataset.row_count or 0
            })
        
        # Create context for AI
        context = f"""
You are a SQL expert assistant. Convert the following natural language query to valid SQL.

Available datasets/tables:
"""
        
        for info in dataset_info:
            context += f"""
Table: {info['table_name']} (Dataset: {info['dataset_name']})
Columns: {', '.join([f"{col['name']} ({col['data_type']})" for col in info['columns']])}
Rows: {info['row_count']}

"""
        
        context += f"""
Natural language query: "{natural_query}"

IMPORTANT NOTES:
- This is SQLite database, so use SQLite syntax
- For table structure: use "PRAGMA table_info(table_name)" instead of "DESCRIBE"
- For listing tables: use "SELECT name FROM sqlite_master WHERE type='table'"
- Avoid MySQL-specific syntax like DESCRIBE, SHOW TABLES, etc.

Please provide:
1. The SQL query (just the query, no explanations)
2. A brief explanation of what the query does
3. Any assumptions or limitations

Respond in this format:
SQL: [your sql query]
EXPLANATION: [brief explanation]
ASSUMPTIONS: [any assumptions made]
"""
        
        ai_service = GeminiAIService()
        result = ai_service.analyze_text(context)
        
        if result.get('success'):
            response_text = result.get('analysis', '')
            
            # Parse the AI response
            sql_query = None
            explanation = None
            assumptions = None
            
            lines = response_text.split('\n')
            for line in lines:
                line = line.strip()
                if line.startswith('SQL:'):
                    sql_query = line.replace('SQL:', '').strip()
                elif line.startswith('EXPLANATION:'):
                    explanation = line.replace('EXPLANATION:', '').strip()
                elif line.startswith('ASSUMPTIONS:'):
                    assumptions = line.replace('ASSUMPTIONS:', '').strip()
            
            # Basic validation
            if not sql_query:
                return {
                    'success': False,
                    'error': 'AI could not generate SQL query from the natural language input',
                    'suggested_sql': None
                }
            
            # Remove common AI response artifacts
            sql_query = sql_query.replace('```sql', '').replace('```', '').strip()
            
            return {
                'success': True,
                'sql_query': sql_query,
                'explanation': explanation or 'AI-generated SQL query',
                'assumptions': assumptions or 'No specific assumptions noted',
                'confidence': 'medium'  # Could be enhanced with confidence scoring
            }
        else:
            return {
                'success': False,
                'error': f'AI translation failed: {result.get("error", "Unknown error")}',
                'suggested_sql': None
            }
            
    except Exception as e:
        return {
            'success': False,
            'error': f'Error in natural language translation: {str(e)}',
            'suggested_sql': None
        }


def update_dataset_with_dataframe(dataset, dataframe):
    """
    Update an existing dataset with new data from a dataframe
    """
    try:
        table_name = dataset.get_table_name()
        from django.db import transaction
        with transaction.atomic():
            # Clear existing data
            with connection.cursor() as cursor:
                cursor.execute(f'DELETE FROM "{table_name}"')
            # Insert new data
            insert_data_to_table(table_name, dataframe, dataset.columns.all())
        return {
            'success': True,
            'message': f'Dataset updated with {len(dataframe)} rows'
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Failed to update dataset: {str(e)}'
        }


def create_dataset_from_dataframe(name, description, owner, dataframe, source_type='api', source_config=None, is_public=False, is_live=False):
    """
    Create a new dataset from a pandas DataFrame
    """
    try:
        from .models import Dataset, DatasetColumn
        
        # Sanitize column names
        original_columns = dataframe.columns.tolist()
        sanitized_columns = [sanitize_column_name(col) for col in original_columns]
        
        # Check for duplicate column names after sanitization
        seen = set()
        for i, col in enumerate(sanitized_columns):
            if col in seen:
                sanitized_columns[i] = f"{col}_{i}"
            seen.add(sanitized_columns[i])
        
        dataframe.columns = sanitized_columns
        
        # Create dataset record
        with transaction.atomic():
            dataset = Dataset.objects.create(
                name=name,
                description=description,
                owner=owner,
                file_type='json',  # Live data is stored as JSON-like structure
                source_type=source_type,
                source_config=source_config or {},
                is_public=is_public,
                is_live=is_live,
                row_count=len(dataframe),
                column_count=len(dataframe.columns)
            )
            
            # Create column records
            for i, col in enumerate(sanitized_columns):
                data_type = detect_data_type(dataframe[col])
                DatasetColumn.objects.create(
                    dataset=dataset,
                    name=col,
                    data_type=data_type,
                    order=i
                )
            
            # Create dynamic table and insert data
            create_dynamic_table(dataset, dataframe)
        
        return {
            'success': True,
            'dataset': dataset,
            'message': f'Dataset "{name}" created successfully with {len(dataframe)} rows'
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Failed to create dataset: {str(e)}'
        }
