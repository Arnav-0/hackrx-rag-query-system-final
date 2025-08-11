#!/bin/bash

# S3 PDF Upload Script
# Simple bash version for quick operations

set -e  # Exit on any error

# Configuration
BUCKET_NAME="hackrx-pdf-documents"
REGION="us-east-1"
OUTPUT_JSON="s3_urls.json"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🚀 S3 PDF Upload Script${NC}"
echo "=================================="

# Check if AWS CLI is installed
if ! command -v aws &> /dev/null; then
    echo -e "${RED}❌ AWS CLI not found. Please install AWS CLI first.${NC}"
    exit 1
fi

# Check if AWS is configured
if ! aws sts get-caller-identity &> /dev/null; then
    echo -e "${RED}❌ AWS not configured. Please run 'aws configure' first.${NC}"
    exit 1
fi

echo -e "${GREEN}✅ AWS CLI configured${NC}"

# Create bucket if it doesn't exist
echo -e "${YELLOW}🪣 Checking/Creating S3 bucket: ${BUCKET_NAME}${NC}"

if aws s3api head-bucket --bucket "$BUCKET_NAME" 2>/dev/null; then
    echo -e "${GREEN}✅ Bucket already exists${NC}"
else
    echo -e "${YELLOW}📦 Creating bucket...${NC}"
    if [ "$REGION" = "us-east-1" ]; then
        aws s3api create-bucket --bucket "$BUCKET_NAME"
    else
        aws s3api create-bucket --bucket "$BUCKET_NAME" --region "$REGION" --create-bucket-configuration LocationConstraint="$REGION"
    fi
    
    # Remove public access block
    aws s3api delete-public-access-block --bucket "$BUCKET_NAME" 2>/dev/null || true
    
    # Create bucket policy for public read
    cat > /tmp/bucket_policy.json << EOF
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "PublicReadGetObject",
            "Effect": "Allow",
            "Principal": "*",
            "Action": "s3:GetObject",
            "Resource": "arn:aws:s3:::${BUCKET_NAME}/*"
        }
    ]
}
EOF
    
    aws s3api put-bucket-policy --bucket "$BUCKET_NAME" --policy file:///tmp/bucket_policy.json || echo -e "${YELLOW}⚠️ Could not set public policy${NC}"
    
    echo -e "${GREEN}✅ Bucket created and configured${NC}"
fi

# Find all PDF files
echo -e "${YELLOW}🔍 Searching for PDF files...${NC}"
mapfile -t PDF_FILES < <(find . -name "*.pdf" -o -name "*.PDF" | grep -v ".git" | sort)

if [ ${#PDF_FILES[@]} -eq 0 ]; then
    echo -e "${RED}❌ No PDF files found!${NC}"
    exit 1
fi

echo -e "${GREEN}📋 Found ${#PDF_FILES[@]} PDF files:${NC}"
for pdf in "${PDF_FILES[@]}"; do
    size=$(du -h "$pdf" | cut -f1)
    echo -e "   • $pdf (${size})"
done

# Initialize JSON output
echo '{' > "$OUTPUT_JSON"
echo '  "upload_info": {' >> "$OUTPUT_JSON"
echo "    \"timestamp\": \"$(date -Iseconds)\"," >> "$OUTPUT_JSON"
echo "    \"bucket_name\": \"$BUCKET_NAME\"," >> "$OUTPUT_JSON"
echo "    \"region\": \"$REGION\"," >> "$OUTPUT_JSON"
echo "    \"total_files\": ${#PDF_FILES[@]}" >> "$OUTPUT_JSON"
echo '  },' >> "$OUTPUT_JSON"
echo '  "files": [' >> "$OUTPUT_JSON"

# Upload files
echo -e "${YELLOW}📤 Uploading files to S3...${NC}"
uploaded_count=0

for i in "${!PDF_FILES[@]}"; do
    pdf="${PDF_FILES[$i]}"
    
    # Generate S3 key (remove leading ./)
    s3_key=$(echo "$pdf" | sed 's|^\./||')
    
    echo -e "${BLUE}   📤 Uploading: $pdf${NC}"
    
    if aws s3 cp "$pdf" "s3://$BUCKET_NAME/$s3_key" --acl public-read; then
        public_url="https://$BUCKET_NAME.s3.amazonaws.com/$s3_key"
        
        # Get file info
        file_size=$(stat -c%s "$pdf" 2>/dev/null || stat -f%z "$pdf" 2>/dev/null)
        file_hash=$(md5sum "$pdf" 2>/dev/null | cut -d' ' -f1 || md5 -q "$pdf" 2>/dev/null)
        
        # Add to JSON (with comma handling)
        if [ $uploaded_count -gt 0 ]; then
            echo '    },' >> "$OUTPUT_JSON"
        fi
        
        echo '    {' >> "$OUTPUT_JSON"
        echo "      \"local_path\": \"$pdf\"," >> "$OUTPUT_JSON"
        echo "      \"filename\": \"$(basename "$pdf")\"," >> "$OUTPUT_JSON"
        echo "      \"s3_key\": \"$s3_key\"," >> "$OUTPUT_JSON"
        echo "      \"public_url\": \"$public_url\"," >> "$OUTPUT_JSON"
        echo "      \"bucket\": \"$BUCKET_NAME\"," >> "$OUTPUT_JSON"
        echo "      \"size_bytes\": $file_size," >> "$OUTPUT_JSON"
        echo "      \"md5_hash\": \"${file_hash:-unknown}\"," >> "$OUTPUT_JSON"
        echo "      \"upload_timestamp\": \"$(date -Iseconds)\"" >> "$OUTPUT_JSON"
        
        echo -e "${GREEN}   ✅ Uploaded: $public_url${NC}"
        ((uploaded_count++))
    else
        echo -e "${RED}   ❌ Failed to upload: $pdf${NC}"
    fi
done

# Close JSON
if [ $uploaded_count -gt 0 ]; then
    echo '    }' >> "$OUTPUT_JSON"
fi
echo '  ]' >> "$OUTPUT_JSON"
echo '}' >> "$OUTPUT_JSON"

# Summary
echo ""
echo "=================================="
echo -e "${GREEN}✅ Upload Complete!${NC}"
echo -e "${BLUE}📊 Summary:${NC}"
echo -e "   • Total files found: ${#PDF_FILES[@]}"
echo -e "   • Successfully uploaded: $uploaded_count"
echo -e "   • S3 Bucket: $BUCKET_NAME"
echo -e "   • URLs saved to: $OUTPUT_JSON"
echo ""

# Show first few URLs
echo -e "${BLUE}🔗 Sample URLs:${NC}"
head -20 "$OUTPUT_JSON" | grep "public_url" | head -3 | sed 's/.*"public_url": "\(.*\)",/   • \1/'

echo ""
echo -e "${GREEN}🎉 Script completed successfully!${NC}"
echo -e "${YELLOW}💡 Tip: Check $OUTPUT_JSON for all URLs and file info${NC}"
