# Application architecture

## Authentication
The application uses OpenID Connect for authentication. Users authenticate
through the company identity provider. After login the API receives a JWT
access token that is valid for 30 minutes.

## Data storage
Customer records are stored in PostgreSQL. Uploaded files are kept in object
storage and only their metadata is saved in the database.

## Deployment
The services run as Docker containers on Kubernetes. Each release goes
through a staging environment before production.
