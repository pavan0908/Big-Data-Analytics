# Data Analytics Platform

A comprehensive Big Data Analytics Platform built with Django that enables CIS/BDA students and analysts to extract actionable insights from large, dynamic datasets with real-time processing and AI-powered analysis capabilities.

## Features

### 🔐 User Authentication & Management
- Secure user registration and login system
- User profile management with avatars
- Activity logging and tracking

### 📊 Dataset Management
- **Multi-format Support**: Upload CSV, XLSX, and JSON files (up to 50MB)
- **Automatic Processing**: Intelligent column type detection and sanitization
- **Dynamic Tables**: Automatically creates optimized database tables for each dataset
- **Visibility Control**: Make datasets public or keep them private
- **Data Preview**: Interactive data preview with pagination

### 🔍 SQL Query Interface
- **Interactive Query Editor**: Write and execute SQL queries with syntax highlighting
- **Safe Execution**: Built-in SQL injection prevention and query validation
- **Real-time Results**: See query results instantly with formatted tables
- **Query History**: Save and manage your frequently used queries

### 📈 Data Visualization (Planned)
- Interactive charts and graphs using Plotly
- Multiple chart types: bar, line, scatter, pie, heatmaps, etc.
- Customizable visualizations with drag-and-drop interface

### 🤖 AI-Powered Analytics (Planned)
- **Automated Analysis**: Descriptive statistics, outlier detection, correlation analysis
- **Smart Recommendations**: AI-generated insights and analysis suggestions
- **Pattern Recognition**: Automatic trend and anomaly detection

## Technology Stack

- **Backend**: Python Django 4.2.7
- **Database**: SQLite (development) / MySQL (production)
- **Frontend**: Bootstrap 5, HTML5, JavaScript
- **Data Processing**: Pandas, NumPy
- **Visualization**: Plotly.js
- **Analytics**: Scikit-learn, SciPy

## Installation & Setup

### Prerequisites
- Python 3.8 or higher
- pip package manager

### Quick Start

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd Data-Analytics
   ```

2. **Create virtual environment**
   ```bash
   python -m venv data_analytics_env
   
   # Windows
   data_analytics_env\Scripts\activate
   
   # macOS/Linux
   source data_analytics_env/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   # Create .env file with the following:
   SECRET_KEY=your-secret-key-here
   DEBUG=True
   DB_NAME=data_analytics_db
   DB_USER=root
   DB_PASSWORD=your_password
   DB_HOST=localhost
   DB_PORT=3306
   ```

5. **Run database migrations**
   ```bash
   python manage.py migrate
   ```

6. **Create superuser account**
   ```bash
   python manage.py createsuperuser
   ```

7. **Start development server**
   ```bash
   python manage.py runserver
   ```

8. **Access the application**
   Open your browser and go to `http://127.0.0.1:8000`

## Usage Guide

### Getting Started

1. **Register an Account**
   - Go to the registration page and create your account
   - Or use the pre-created admin account (username: admin, password: admin123)

2. **Upload Your First Dataset**
   - Click "Upload Dataset" from the dashboard or datasets page
   - Choose a CSV, XLSX, or JSON file (sample_data.csv is included)
   - Fill in dataset name and description
   - Choose whether to make it public or private
   - Click "Upload Dataset"

3. **Explore Your Data**
   - View dataset details including column information and data preview
   - Use the Query interface to run SQL queries on your data
   - Create visualizations to better understand your data patterns

### Sample Queries

Once you've uploaded the sample dataset, try these SQL queries:

```sql
-- View all data
SELECT * FROM dataset_1_sample_employees;

-- Count employees by department
SELECT Department, COUNT(*) as employee_count 
FROM dataset_1_sample_employees 
GROUP BY Department;

-- Average salary by department
SELECT Department, AVG(Salary) as avg_salary 
FROM dataset_1_sample_employees 
GROUP BY Department;

-- Find employees with salary above average
SELECT Name, Department, Salary 
FROM dataset_1_sample_employees 
WHERE Salary > (SELECT AVG(Salary) FROM dataset_1_sample_employees);
```

### File Format Guidelines

#### CSV Files
- First row should contain column headers
- Use comma as delimiter
- UTF-8 encoding recommended
- Maximum file size: 50MB

#### Excel Files (.xlsx, .xls)
- Data should be in the first sheet
- First row should contain headers
- Avoid merged cells for best results

#### JSON Files
- Use array of objects format: `[{"col1": "value1", "col2": "value2"}, ...]`
- Ensure consistent object structure
- Valid JSON syntax required

## Project Structure

```
Data-Analytics/
├── data_analytics_platform/    # Main Django project
├── core/                       # Core app (auth, dashboard)
├── datasets/                   # Dataset management app
├── analytics/                  # AI analytics app
├── templates/                  # HTML templates
├── static/                     # CSS, JS, images
├── media/                      # Uploaded files
├── requirements.txt            # Python dependencies
├── sample_data.csv            # Sample dataset for testing
└── README.md                  # This file
```

## API Endpoints

### Dataset APIs
- `GET /datasets/api/dataset/{id}/columns/` - Get dataset column information
- `GET /datasets/api/dataset/{id}/data/` - Get dataset data with pagination
- `POST /datasets/query/execute/` - Execute SQL queries

### Authentication
- `POST /login/` - User login
- `POST /register/` - User registration
- `GET /dashboard/` - User dashboard

## Security Features

- CSRF protection on all forms
- SQL injection prevention in query execution
- User-based data access control
- Secure file upload with type validation
- Activity logging for audit trails

## Development Status

### ✅ Completed Features
- User authentication and profile management
- Dataset upload and management (CSV, XLSX, JSON)
- Dynamic table creation and data storage
- SQL query interface with real-time execution
- Data preview and exploration
- Clean, responsive UI with Bootstrap

### 🚧 In Progress
- Data visualization with Plotly
- AI-powered analytics and recommendations
- Advanced query features (JOINs, UNIONs)

### 📋 Planned Features
- Real-time data streaming
- Advanced analytics (clustering, regression)
- Data export functionality
- Collaborative features
- API documentation with Swagger
- Docker containerization

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/new-feature`)
3. Commit your changes (`git commit -am 'Add new feature'`)
4. Push to the branch (`git push origin feature/new-feature`)
5. Create a Pull Request

## Troubleshooting

### Common Issues

1. **Database Connection Error**
   - Check your database credentials in `.env`
   - Ensure MySQL server is running (if using MySQL)
   - For SQLite (default), no additional setup required

2. **File Upload Issues**
   - Check file size (max 50MB)
   - Ensure file format is supported (CSV, XLSX, JSON)
   - Check file permissions

3. **Query Execution Errors**
   - Ensure table names match dataset names
   - Use double quotes around table/column names with spaces
   - Check SQL syntax

## License

This project is developed for educational purposes. Please check with your institution regarding usage and distribution policies.

## Support

For issues, questions, or contributions, please create an issue in the project repository or contact the development team.