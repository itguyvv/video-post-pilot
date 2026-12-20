# Security

Report vulnerabilities privately through GitHub private vulnerability reporting when enabled. Avoid public issues containing account details, browser data or unpublished media.

Use a dedicated operating system account for shared machines. The local database, thumbnails and browser sessions live under ~/.video-post-pilot unless VPP_HOME is set. Treat this directory and the running workspace URL as private. Never expose the loopback server remotely.

Visual assistance is opt-in. Label or editor crops may include site data. In external mode pending crops are stored temporarily in SQLite and accessible to local CLI and MCP clients. Only enable image input for trusted providers and agents. Review data policies before using a cloud endpoint.

Use trusted videos and local recipes only. CLI access has the same privileges as the current OS user. MCP clients can read draft copy across profiles and write review decisions. Connect trusted agents only. Cloud models receive draft text and constraints. Keep API credentials in the environment.

Use accounts you control and follow each platform’s rules. Resolve sign-in challenges manually. A submitted task may still be private, scheduled or under review.
