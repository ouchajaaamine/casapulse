resource "aws_eip" "node" {
  domain = "vpc"

  tags = {
    Name = "casapulse-node"
  }
}
