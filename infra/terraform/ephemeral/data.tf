data "terraform_remote_state" "persistent" {
  backend = "s3"

  config = {
    bucket = "casapulse-tfstate-737046011294"
    key    = "persistent/terraform.tfstate"
    region = "eu-west-3"
  }
}

data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/26.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}
