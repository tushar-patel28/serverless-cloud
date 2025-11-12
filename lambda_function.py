import json
import boto3
import os
from datetime import datetime
import requests

# Initialize AWS clients
dynamodb = boto3.resource('dynamodb')
secretsmanager = boto3.client('secretsmanager')

# DynamoDB table for tracking sent emails
table_name = os.environ.get('DYNAMODB_TABLE', 'email-tracking')
sendgrid_secret_arn = os.environ.get('SENDGRID_SECRET_ARN')
sender_email = os.environ.get('SENDER_EMAIL', 'noreply@pateltushar.me')

# Cache for SendGrid API key (to avoid fetching on every invocation)
_sendgrid_api_key = None


def get_sendgrid_api_key():
    """Fetch SendGrid API key from Secrets Manager"""
    global _sendgrid_api_key
    
    if _sendgrid_api_key is None:
        try:
            print(f"Fetching SendGrid API key from Secrets Manager: {sendgrid_secret_arn}")
            response = secretsmanager.get_secret_value(SecretId=sendgrid_secret_arn)
            secret = json.loads(response['SecretString'])
            _sendgrid_api_key = secret['api_key']
            print("Successfully retrieved SendGrid API key")
        except Exception as e:
            print(f"Error fetching SendGrid API key: {str(e)}")
            raise
    
    return _sendgrid_api_key


def lambda_handler(event, context):
    """
    Lambda function triggered by SNS to send verification emails.
    Tracks emails in DynamoDB to prevent duplicates.
    """
    
    print(f"Received event: {json.dumps(event)}")
    
    try:
        # Parse SNS message
        sns_message = json.loads(event['Records'][0]['Sns']['Message'])
        print(f"SNS message: {json.dumps(sns_message)}")
        
        email = sns_message['email']
        token = sns_message['token']
        first_name = sns_message['first_name']
        domain = sns_message['domain']
        
        print(f"Processing verification for email: {email}, token: {token}")
        
        # Check if email already sent
        if is_email_sent(email, token):
            print(f"Email already sent to {email} with token {token}")
            return {
                'statusCode': 200,
                'body': json.dumps('Email already sent')
            }
        
        # Send verification email
        # Use URL encoding for email parameter to handle special characters
        from urllib.parse import quote
        verification_link = f"http://{domain}/v1/user/verify?email={quote(email)}&token={token}"
        print(f"Verification link: {verification_link}")
        
        send_verification_email(email, first_name, verification_link)
        
        # Track email in DynamoDB
        track_email(email, token)
        
        print(f"Verification email sent successfully to {email}")
        
        return {
            'statusCode': 200,
            'body': json.dumps('Email sent successfully')
        }
        
    except Exception as e:
        print(f"ERROR: Failed to process message: {str(e)}")
        import traceback
        print(f"Traceback: {traceback.format_exc()}")
        raise


def is_email_sent(email, token):
    """Check if email with this token was already sent"""
    table = dynamodb.Table(table_name)
    
    try:
        print(f"Checking DynamoDB for email: {email}, token: {token}")
        response = table.get_item(
            Key={
                'email': email,
                'token': token
            }
        )
        exists = 'Item' in response
        print(f"Email already sent: {exists}")
        return exists
    except Exception as e:
        print(f"Error checking DynamoDB: {str(e)}")
        return False


def track_email(email, token):
    """Store email sending record in DynamoDB"""
    table = dynamodb.Table(table_name)
    
    try:
        print(f"Storing email record in DynamoDB: {email}, {token}")
        table.put_item(
            Item={
                'email': email,
                'token': token,
                'timestamp': datetime.utcnow().isoformat(),
                'ttl': int(datetime.utcnow().timestamp()) + (60 * 60 * 24 * 7)  # 7 days TTL
            }
        )
        print("Successfully stored email record")
    except Exception as e:
        print(f"Error storing in DynamoDB: {str(e)}")
        raise


def send_verification_email(email, first_name, verification_link):
    """Send verification email using SendGrid API"""
    
    try:
        sendgrid_api_key = get_sendgrid_api_key()
        
        url = "https://api.sendgrid.com/v3/mail/send"
        
        headers = {
            "Authorization": f"Bearer {sendgrid_api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "personalizations": [
                {
                    "to": [{"email": email}],
                    "subject": "Verify your email address"
                }
            ],
            "from": {"email": sender_email},
            "content": [
                {
                    "type": "text/plain",
                    "value": f"""
Hi {first_name},

Thank you for creating an account!

Please verify your email address by clicking the link below:
{verification_link}

This link will expire in 1 minutes.

If you didn't create an account, please ignore this email.

Thanks,
The Team
"""
                },
                {
                    "type": "text/html",
                    "value": f"""
<html>
<body>
  <h2>Hi {first_name},</h2>
  <p>Thank you for creating an account!</p>
  <p>Please verify your email address by clicking the link below:</p>
  <p><a href="{verification_link}">Verify Email</a></p>
  <p>This link will expire in 1 minutes.</p>
  <p>If you didn't create an account, please ignore this email.</p>
  <br>
  <p>Thanks,<br>The Team</p>
</body>
</html>
"""
                }
            ]
        }
        
        print(f"Sending email to SendGrid API...")
        response = requests.post(url, headers=headers, json=data)
        
        print(f"SendGrid response status: {response.status_code}")
        print(f"SendGrid response body: {response.text}")
        
        if response.status_code not in [200, 202]:
            raise Exception(f"SendGrid API error: {response.status_code} - {response.text}")
        
        print(f"Email sent successfully to {email}")
        
    except Exception as e:
        print(f"Error sending email: {str(e)}")
        raise