terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.90"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
  required_version = ">= 1.5.0"
}

provider "azurerm" {
  features {
    key_vault {
      purge_soft_delete_on_destroy    = true
      recover_soft_deleted_key_vaults = true
    }
  }
}

# ─────────────────────────────────────────────
# Random suffix to ensure globally unique names
# ─────────────────────────────────────────────
resource "random_string" "suffix" {
  length  = 6
  special = false
  upper   = false
}

locals {
  suffix = random_string.suffix.result
  tags = {
    project     = var.project_name
    environment = var.environment
    managed_by  = "terraform"
  }
}

# ─────────────────────────────────────────────
# Resource Group
# ─────────────────────────────────────────────
resource "azurerm_resource_group" "main" {
  name     = var.resource_group_name
  location = var.resource_group_location
  tags     = local.tags
}

# ─────────────────────────────────────────────
# Storage Account (required by Azure Functions)
# ─────────────────────────────────────────────
resource "azurerm_storage_account" "functions" {
  name                     = "st${var.project_name}${local.suffix}"
  resource_group_name      = azurerm_resource_group.main.name
  location                 = var.location
  account_tier             = "Standard"
  account_replication_type = "LRS"  # Locally redundant — cheapest for dev/portfolio
  tags                     = local.tags
}

# ─────────────────────────────────────────────
# Application Insights (monitoring & logging)
# ─────────────────────────────────────────────
resource "azurerm_log_analytics_workspace" "main" {
  name                = "law-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  sku                 = "PerGB2018"
  retention_in_days   = 30  # Keep costs low — only 30 days of logs
  tags                = local.tags
}

resource "azurerm_application_insights" "main" {
  name                = "appi-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  workspace_id        = azurerm_log_analytics_workspace.main.id
  application_type    = "web"
  tags                = local.tags
}

# ─────────────────────────────────────────────
# Azure Function App (Consumption plan = pay per execution)
# This is the core difference from App Service.
# Cost: $0 when idle, ~$0.20/1M executions after free tier.
# ─────────────────────────────────────────────
resource "azurerm_service_plan" "functions" {
  name                = "asp-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  os_type             = "Linux"
  sku_name            = "Y1"  # Y1 = Consumption (serverless). Change to B1 if you need always-on.
  tags                = local.tags
}

resource "azurerm_linux_function_app" "main" {
  name                       = "func-${var.project_name}-${local.suffix}"
  resource_group_name        = azurerm_resource_group.main.name
  location                   = var.location
  service_plan_id            = azurerm_service_plan.functions.id
  storage_account_name       = azurerm_storage_account.functions.name
  storage_account_access_key = azurerm_storage_account.functions.primary_access_key

  identity {
    type = "SystemAssigned"  # Managed identity — allows Function to access Key Vault without passwords
  }

  site_config {
    application_stack {
      python_version = "3.12"
    }
    application_insights_connection_string = azurerm_application_insights.main.connection_string
    application_insights_key               = azurerm_application_insights.main.instrumentation_key
  }

  app_settings = {
    "FUNCTIONS_WORKER_RUNTIME"                = "python"
    "COSMOS_DB_CONNECTION_STRING"             = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.cosmos_connection.id})"
    "OPENAI_API_KEY"                          = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.openai_api_key.id})"
    "OPENAI_ENDPOINT"                         = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.openai_endpoint.id})"
    "APPLICATIONINSIGHTS_CONNECTION_STRING"   = azurerm_application_insights.main.connection_string
  }

  tags = local.tags
}

# ─────────────────────────────────────────────
# Cosmos DB (Serverless = pay per RU consumed, not reserved)
# Best for chatbots: bursty, irregular traffic.
# Cost: ~$0.25 per million RUs.
# ─────────────────────────────────────────────
resource "azurerm_cosmosdb_account" "main" {
  name                = "cosmos-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  offer_type          = "Standard"
  kind                = "GlobalDocumentDB"

  capabilities {
    name = "EnableServerless"  # Serverless mode — no minimum RU/s reservation
  }

  consistency_policy {
    consistency_level = "Session"  # Balanced: consistent reads within session, low cost
  }

  geo_location {
    location          = var.location
    failover_priority = 0
  }

  tags = local.tags
}

resource "azurerm_cosmosdb_sql_database" "main" {
  name                = "chatbot-db"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
}

resource "azurerm_cosmosdb_sql_container" "conversations" {
  name                = "conversations"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  database_name       = azurerm_cosmosdb_sql_database.main.name
  partition_key_paths = ["/userId"]  # Partition by user — ensures fast lookups per user

  # Auto-delete conversations older than 90 days (saves storage cost)
  default_ttl = 7776000  # 90 days in seconds
}

resource "azurerm_cosmosdb_sql_container" "user_profiles" {
  name                = "user_profiles"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  database_name       = azurerm_cosmosdb_sql_database.main.name
  partition_key_paths = ["/userId"]
}

# ─────────────────────────────────────────────
# Key Vault (secrets management)
# ─────────────────────────────────────────────
data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "main" {
  name                        = "kv-${var.project_name}-${local.suffix}"
  resource_group_name         = azurerm_resource_group.main.name
  location                    = var.location
  enabled_for_disk_encryption = false
  tenant_id                   = data.azurerm_client_config.current.tenant_id
  soft_delete_retention_days  = 7
  purge_protection_enabled    = false  # Set true for production/compliance
  sku_name                    = "standard"
  tags                        = local.tags
}

# Your user account can view/edit secrets
resource "azurerm_key_vault_access_policy" "user" {
  key_vault_id = azurerm_key_vault.main.id
  tenant_id    = data.azurerm_client_config.current.tenant_id
  object_id    = data.azurerm_client_config.current.object_id

  secret_permissions = [
    "Get", "List", "Set", "Delete", "Purge", "Recover"
  ]
}

# Function App managed identity can READ secrets (not write — least privilege)
resource "azurerm_key_vault_access_policy" "function_app" {
  key_vault_id = azurerm_key_vault.main.id
  tenant_id    = azurerm_linux_function_app.main.identity[0].tenant_id
  object_id    = azurerm_linux_function_app.main.identity[0].principal_id

  secret_permissions = [
    "Get", "List"
  ]
}

# ─────────────────────────────────────────────
# Key Vault Secrets
# ─────────────────────────────────────────────
resource "azurerm_key_vault_secret" "cosmos_connection" {
  name         = "cosmos-db-connection-string"
  value        = azurerm_cosmosdb_account.main.primary_sql_connection_string
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.user]
}

resource "azurerm_key_vault_secret" "openai_api_key" {
  name         = "openai-api-key"
  value        = var.openai_api_key
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.user]
}

resource "azurerm_key_vault_secret" "openai_endpoint" {
  name         = "openai-endpoint"
  value        = var.openai_endpoint
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.user]
}
