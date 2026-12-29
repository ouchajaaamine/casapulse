locals {
  persistent = data.terraform_remote_state.persistent.outputs
}

resource "aws_key_pair" "node" {
  key_name   = "casapulse"
  public_key = file(pathexpand(var.ssh_public_key_path))
}

resource "aws_instance" "node" {
  # checkov:skip=CKV_AWS_135:m7i-flex is EBS-optimized by design; setting the flag would only force a rebuild
  # checkov:skip=CKV_AWS_126:detailed CloudWatch monitoring is paid; Prometheus does the monitoring (phase 5)
  ami                    = data.aws_ssm_parameter.ubuntu.insecure_value
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.node.id]
  iam_instance_profile   = local.persistent.node_instance_profile
  key_name               = aws_key_pair.node.key_name

  user_data = templatefile("${path.module}/k3s-install.sh.tftpl", {
    k3s_version = var.k3s_version
    public_ip   = local.persistent.eip_public_ip
  })
  user_data_replace_on_change = true

  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2 # pods filtered by NetworkPolicy
  }

  lifecycle {
    ignore_changes = [ami]
  }

  tags = {
    Name = "casapulse-node"
  }
}

resource "aws_eip_association" "node" {
  instance_id   = aws_instance.node.id
  allocation_id = local.persistent.eip_allocation_id
}
