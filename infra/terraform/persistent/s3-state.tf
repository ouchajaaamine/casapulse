data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "tfstate" {
  # checkov:skip=CKV2_AWS_62:no consumer for S3 event notifications
  # checkov:skip=CKV_AWS_18:access logs need another bucket and cost money; CloudTrail records API calls
  # checkov:skip=CKV_AWS_144:cross-region replication doubles storage cost; data can be rebuilt
  # checkov:skip=CKV_AWS_145:SSE-S3 (AES256) is enough here; a KMS key costs 1 $/month plus requests
  bucket = "casapulse-tfstate-${data.aws_caller_identity.current.account_id}"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# keep old state versions for 90 days, enough to roll back a bad apply
resource "aws_s3_bucket_lifecycle_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id

  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 90
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}
