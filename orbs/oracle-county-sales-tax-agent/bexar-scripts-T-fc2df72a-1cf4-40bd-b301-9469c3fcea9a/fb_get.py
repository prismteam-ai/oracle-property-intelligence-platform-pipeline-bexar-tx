# read-only GET from Filebase S3; usage: fb_get.py key outpath
import os,sys,boto3
s=boto3.client('s3',endpoint_url='https://s3.filebase.com',aws_access_key_id=os.environ['FILEBASE_ACCESS_KEY'],aws_secret_access_key=os.environ['FILEBASE_SECRET_KEY'],region_name='us-east-1')
s.download_file(os.environ['FILEBASE_BUCKET'],sys.argv[1],sys.argv[2]); print('ok',os.path.getsize(sys.argv[2]))
