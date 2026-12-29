data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "node" {
  name               = "casapulse-node"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
}

# bedrock comes later (phase 8)
data "aws_iam_policy_document" "node" {
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }

  statement {
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }

  # External Secrets reads the app secrets stored under /casapulse/
  statement {
    actions   = ["ssm:GetParameter", "ssm:GetParameters", "ssm:GetParametersByPath"]
    resources = ["arn:aws:ssm:eu-west-3:${data.aws_caller_identity.current.account_id}:parameter/casapulse/*"]
  }
}

resource "aws_iam_role_policy" "node" {
  name   = "casapulse-node"
  role   = aws_iam_role.node.id
  policy = data.aws_iam_policy_document.node.json
}

resource "aws_iam_instance_profile" "node" {
  name = "casapulse-node"
  role = aws_iam_role.node.name
}
