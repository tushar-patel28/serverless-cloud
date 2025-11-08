import json
import boto3
import os
from datetime import datetime
import requests

# Initialize DynamoDB client
dynamodb = boto3.resource('dynamodb')

# DynamoDB table for tracking sent emails
table_name = os.environ.get('DYNAMODB_TABLE', 'email-tracking')

def lambda_handler(event, context):
    """
    Lambda function triggered by SNS to send verification emails.
    Tracks emails in DynamoDB to prevent duplicates.
    """
    
    try:
        # Parse SNS message
        sns_message = json.loads(event['Records'][0]['Sns']['Message'])
        
        email = sns_message['email']
        token = sns_message['token']
        first_name = sns_message['first_name']
        domain = sns_message['domain']
        
        # Check if email already sent
        if is_email_sent(email, token):
            print(f"Email already sent to {email} with token {token}")
            return {
                'statusCode': 200,
                'body': json.dumps('Email already sent')
            }
        
        # Send verification email
        verification_link = f"http://{domain}/v1/user/verify?email={email}&token={token}"
        
        send_verification_email(email, first_name, verification_link)
        
        # Track email in DynamoDB
        track_email(email, token)
        
        print(f"Verification email sent to {email}")
        
        return {
            'statusCode': 200,
            'body': json.dumps('Email sent successfully')
        }
        
    except Exception as e:
        print(f"Error processing message: {str(e)}")
        raise


def is_email_sent(email, token):
    """Check if email with this token was already sent"""
    table = dynamodb.Table(table_name)
    
    try:
        response = table.get_item(
            Key={
                'email': email,
                'token': token
            }
        )
        return 'Item' in response
    except Exception as e:
        print(f"Error checking DynamoDB: {str(e)}")
        return False


def track_email(email, token):
    """Store email sending record in DynamoDB"""
    table = dynamodb.Table(table_name)
    
    table.put_item(
        Item={
            'email': email,
            'token': token,
            'timestamp': datetime.utcnow().isoformat(),
            'ttl': int(datetime.utcnow().timestamp()) + (60 * 60 * 24 * 7)  # 7 days TTL
        }
    )


def send_verification_email(email, first_name, verification_link):
    """Send verification email using SendGrid API"""
    
    sendgrid_api_key = os.environ.get('SENDGRID_API_KEY')
    sender_email = os.environ.get('SENDER_EMAIL', 'noreply@pateltushar.me')
    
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

This link will expire in 2 minutes.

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
  <p>This link will expire in 2 minutes.</p>
  <p>If you didn't create an account, please ignore this email.</p>
  <br>
  <p>Thanks,<br>The Team</p>
</body>
</html>
"""
            }
        ]
    }
    
    response = requests.post(url, headers=headers, json=data)
    
    if response.status_code not in [200, 202]:
        raise Exception(f"SendGrid API error: {response.status_code} - {response.text}")
    
    print(f"Email sent successfully to {email}")