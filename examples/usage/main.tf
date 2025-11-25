# OpenTofu HTTP Backend Configuration
# This example demonstrates basic usage with authentication
#
# Required environment variables:
#   TF_HTTP_ADDRESS        - Backend URL (e.g., http://localhost:8000/my-project)
#   TF_HTTP_LOCK_ADDRESS   - Lock URL (e.g., http://localhost:8000/my-project/lock)
#   TF_HTTP_UNLOCK_ADDRESS - Unlock URL (e.g., http://localhost:8000/my-project/unlock)
#   TF_HTTP_USERNAME       - Username for authentication
#   TF_HTTP_PASSWORD       - Password for authentication
#
# See examples/README.md for setup instructions
terraform {
  backend "http" {
    # All configuration is provided via environment variables
  }
}

resource "null_resource" "example" {
  triggers = {
    always_run = timestamp()
  }

  provisioner "local-exec" {
    command = "echo Hello from the custom HTTP backend for OpenTofu!"
  }
}
