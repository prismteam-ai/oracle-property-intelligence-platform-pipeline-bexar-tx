import os, sys, boto3
s3 = boto3.client("s3", endpoint_url="https://s3.filebase.com", aws_access_key_id=os.environ["FILEBASE_ACCESS_KEY"], aws_secret_access_key=os.environ["FILEBASE_SECRET_KEY"], region_name="us-east-1", config=__import__("botocore.config").config.Config(retries={"max_attempts": 8, "mode": "adaptive"}))
op, key, path = sys.argv[1:4]
if op == "get": s3.download_file(os.environ["FILEBASE_BUCKET"], key, path)
else: s3.upload_file(path, os.environ["FILEBASE_BUCKET"], key); print(s3.head_object(Bucket=os.environ["FILEBASE_BUCKET"], Key=key)["ContentLength"])
