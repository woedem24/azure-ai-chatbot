variable "subscription_id" {
  description = "Azure subscription ID (required by azurerm v4 provider)"
  type        = string
}

variable "resource_group_name" {
  description = "Name of the Azure resource group"
  type        = string
  default     = "rg-chatbot-prod"
}

variable "location" {
  description = "Azure region for compute resources (Functions, Cosmos, etc.)"
  type        = string
  default     = "East US"
}

variable "resource_group_location" {
  description = "Azure region for the resource group itself (kept where it was created so the existing OpenAI resource is not disturbed)"
  type        = string
  default     = "East US 2"
}

variable "project_name" {
  description = "Short project name used in resource naming"
  type        = string
  default     = "chatbot"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "prod"
}

variable "openai_api_key" {
  description = "Azure OpenAI API key (sensitive — stored in Key Vault)"
  type        = string
  sensitive   = true
}

variable "openai_endpoint" {
  description = "Azure OpenAI endpoint URL"
  type        = string
  sensitive   = true
}
