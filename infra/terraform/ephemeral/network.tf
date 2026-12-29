resource "aws_vpc" "main" {
  # checkov:skip=CKV2_AWS_11:flow logs cost CloudWatch money; one throwaway node, destroyed every evening
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true

  tags = {
    Name = "casapulse"
  }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "casapulse"
  }
}

resource "aws_subnet" "public" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.1.0/24"
  availability_zone = "eu-west-3a"

  # the node needs internet at boot, before the eip is attached (no NAT gateway by design)
  # checkov:skip=CKV_AWS_130:public subnet on purpose, see above
  map_public_ip_on_launch = true

  tags = {
    Name = "casapulse-public"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = {
    Name = "casapulse-public"
  }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# nothing uses the VPC's default security group: strip all its rules
resource "aws_default_security_group" "default" {
  vpc_id = aws_vpc.main.id
}
