resource "aws_eip" "node" {
  # checkov:skip=CKV2_AWS_19:kept while the node is destroyed every evening, so the URL never changes
  domain = "vpc"

  tags = {
    Name = "casapulse-node"
  }
}
