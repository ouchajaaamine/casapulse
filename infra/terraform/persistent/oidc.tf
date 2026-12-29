# GitHub Actions gets short-lived AWS credentials through OIDC: no access key is stored anywhere.
# The role can only read, which is enough for `terraform plan`; `apply` stays on Amine's PC.

locals {
  # GitHub sends the immutable subject: owner and repo ids are part of it, so a repo
  # recreated under the same name elsewhere could never get this role
  github_sub = "repo:ouchajaaamine@155866986/casapulse@1499283646"
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "ci_assume" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # only workflows of this repository, any branch or pull request
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_sub}:*"]
    }
  }
}

resource "aws_iam_role" "ci_plan" {
  name                 = "casapulse-ci-plan"
  assume_role_policy   = data.aws_iam_policy_document.ci_assume.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "ci_plan" {
  # checkov:skip=CKV_AWS_356:ec2:Describe* and iam:Get/List have no resource-level scoping; read-only
  # read the Terraform state (plan runs with -lock=false, so no write is needed)
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.tfstate.arn]
  }

  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.tfstate.arn}/*"]
  }

  # bucket settings only, never the objects of the data bucket
  statement {
    actions   = ["s3:GetBucket*", "s3:GetEncryptionConfiguration", "s3:GetLifecycleConfiguration", "s3:GetAccelerateConfiguration", "s3:GetReplicationConfiguration", "s3:ListBucket"]
    resources = [aws_s3_bucket.tfstate.arn, aws_s3_bucket.data.arn]
  }

  # what both stacks describe during a plan
  statement {
    actions   = ["ec2:Describe*", "iam:Get*", "iam:List*"]
    resources = ["*"]
  }

  # the public parameter that gives the latest Ubuntu AMI
  statement {
    actions   = ["ssm:GetParameter", "ssm:GetParameters"]
    resources = ["arn:aws:ssm:eu-west-3::parameter/aws/service/canonical/*"]
  }
}

resource "aws_iam_role_policy" "ci_plan" {
  name   = "casapulse-ci-plan"
  role   = aws_iam_role.ci_plan.id
  policy = data.aws_iam_policy_document.ci_plan.json
}
