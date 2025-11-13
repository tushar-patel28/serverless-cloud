# Serverless - Lambda Functions

Lambda function for email verification service.

## Local Development
```bash
pip install -r requirements.txt
```

## Deployment
Automated via GitHub Actions on push to main.
```

**3. Create `requirements.txt`:**
```
boto3>=1.28.0
requests>=2.31.0

Environment in workflow to decide where to deploy

