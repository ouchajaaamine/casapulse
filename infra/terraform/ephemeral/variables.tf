variable "my_ip" {
  description = "public IP allowed on ssh and the k3s api"
  type        = string
}

variable "instance_type" {
  type    = string
  default = "m7i-flex.large"
}

variable "k3s_version" {
  type    = string
  default = "v1.37.4+k3s1"
}

variable "ssh_public_key_path" {
  type    = string
  default = "~/.ssh/casapulse.pub"
}
