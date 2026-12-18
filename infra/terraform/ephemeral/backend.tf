terraform {
  backend "s3" {
    bucket       = "casapulse-tfstate-737046011294"
    key          = "ephemeral/terraform.tfstate"
    region       = "eu-west-3"
    use_lockfile = true
    encrypt      = true
  }
}
