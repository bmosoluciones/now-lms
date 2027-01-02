# Configuring NOW-LMS

There are several options to set the system configuration. For example, if you are running NOW-LMS on a dedicated server, most of the time system administrators prefer to save configuration options in a file saved on the file system. For administrators using a container-based environment or a serverless setup, setting up configuration via environment variables can be more convenient.

## Environment Variables:

NOW-LMS loads its configuration from environment variables by default. You can set environment variables via command line, but this is not recommended for production. You can set your environment variables via:

1. A Dockerfile or Containerfile.
2. In a systemd unit file.
3. In a startup script.

### Setting Environment Variables in Bash:

```bash
# Example of setting up variables in bash shell
export FLASK_APP=now_lms
export SECRET_KEY=set_a_very_secure_secret_key
export DATABASE_URL=postgresql+psycopg://scott:tiger@localhost/mydatabase
lmsctl serve
```

### Example systemd Unit File:

In most modern Linux distributions, systemd is the init service. You can set your own services by writing a unit file:

```ini
[Unit]
Description=NOW - Learning Management System

[Service]
Environment=FLASK_APP=now_lms
Environment=SECRET_KEY=set_a_very_secure_secret_key
Environment=DATABASE_URL=postgresql+psycopg://scott:tiger@localhost/mydatabase
ExecStart=/usr/bin/lmsctl serve

[Install]
WantedBy=multi-user.target
```

### Dockerfile Environment Variables:

Most of the time you will want to save Docker environment variables in a `compose.yml` file:

```yaml
services:
    web:
        image: quay.io/bmosoluciones/now_lms
        environment:
            - SECRET_KEY=set_a_very_secure_secret_key
            - DATABASE_URL=postgresql+psycopg://scott:tiger@localhost/mydatabase
        ports:
            - "8080:8080"
```

## Configuration via Config File (ConfigObj):

NOW-LMS supports loading **core configuration** from files using the [ConfigObj](http://configobj.readthedocs.io/) library. This provides flexibility for system administrators who prefer file-based configuration management in Linux environments.

**Important Note**: Only core configuration variables can be set via configuration files. Many application-specific options must be configured exclusively through environment variables.

### File Search Order

NOW-LMS searches for configuration files in the following order, using the first file found:

1. **Environment variable**: `NOW_LMS_CONFIG=/path/to/config.conf`
2. **System-wide config**: `/etc/now-lms/now-lms.conf`
3. **Alternative system config**: `/etc/now-lms.conf`
4. **User config**: `~/.config/now-lms/now-lms.conf`
5. **Local config**: `./now-lms.conf` (current directory)

### Configuration File Format

Configuration files use a simple INI-like format supported by ConfigObj and can contain **core configuration variables only**:

```ini
# Core configuration (supported in config files)
SECRET_KEY = set_a_very_secure_secret_key
DATABASE_URL = postgresql+psycopg://scott:tiger@localhost/mydatabase

# Cache configuration (supported in config files)
REDIS_URL = redis://localhost:6379/0
CACHE_MEMCACHED_SERVERS = 127.0.0.1:11211

# Note: Directory paths (NOW_LMS_DATA_DIR, NOW_LMS_THEMES_DIR), application-specific
# variables (NOW_LMS_*), MAIL_*, LMS_*, and LOG_LEVEL must be set as environment
# variables only because they are read during early module initialization before
# the config file is loaded.
```

### Configuration Priority

The configuration loading follows this priority order (highest to lowest):

1. **config_overrides** (programmatic overrides)
2. **Environment variables** (highest priority for runtime)
3. **Configuration file** (if found in search paths)
4. **Default values** (built-in defaults)

This means environment variables will always override file configuration, allowing administrators to selectively override specific settings without modifying configuration files.

### Alias Support

For convenience, the following aliases are supported in configuration files:

- `DATABASE_URL` → automatically mapped to `SQLALCHEMY_DATABASE_URI`
- `REDIS_URL` → automatically mapped to `CACHE_REDIS_URL`

Both the alias and the canonical name will be available in the application configuration.

### Example Usage

```bash
# Create system-wide configuration
sudo mkdir -p /etc/now-lms
sudo tee /etc/now-lms/now-lms.conf > /dev/null << EOF
SECRET_KEY = your_secure_secret_key
DATABASE_URL = postgresql+psycopg://nowlms:password@localhost/nowlms_db
EOF

# Set appropriate permissions
sudo chmod 600 /etc/now-lms/now-lms.conf
sudo chown now-lms:now-lms /etc/now-lms/now-lms.conf

# Start NOW-LMS (will automatically load the config file)
lmsctl serve
```

### Security Considerations

- **File Permissions**: Set configuration files to mode `0600` (readable only by owner) to protect sensitive values like `SECRET_KEY`
- **Environment Override**: Use environment variables to override sensitive settings in production without modifying files
- **Optional Dependency**: ConfigObj is an optional dependency; the system works normally without it using environment variables

### Logging

When a configuration file is loaded, NOW-LMS will log an informational message:

```
INFO: Loading configuration from file: /etc/now-lms/now-lms.conf
```

## Ad hoc configuration:

You can can also configure NOW-LMS at run time setting configuration values in the `config` dictionary of the main Flask app.

```
from now_lms import lms_app

# Configure your app:
lms_app.config["SECRET_KEY"] = "set_a_very_secure_secret_key"
lms_app.config["SQLALCHEMY_DATABASE_URI"] = "database_uri"

app = lms_app
```

Note that initial log messages will refer to the default options because you are overwritten options before the initial import of the app.

## Configuration options:

You can use the following options to configure NOW-LMS:

### Core Configuration (Required)

- **SECRET_KEY** (<span style="color:red">required</span>): A secure string used to secure the login process, form
  validation, JWT tokens and other sensitive data. Must be unique and kept secret.
- **DATABASE_URL** (<span style="color:red">required</span>): Note that this is a user friendly alias to
  `SQLALCHEMY_DATABASE_URI`, must be a valid SQLAlchemy connection string. Supported databases are SQLite, MySQL and
  PostgreSQL. MariaDB should work out of the box but we do not test the release against this database engine. Check the
  [SQLAlchemy docs](https://docs.sqlalchemy.org/en/20/core/engines.html) for valid connection string examples. The
  PyMySQL (MySQL) and psycopg (PostgreSQL) database drivers are installed as dependencies, other database engines may
  require manual driver setup.

### Cache Configuration (Optional)

- **REDIS_URL** (<span style="color:green">optional</span>): User friendly alias to `CACHE_REDIS_URL`. Connection
  string to use [Redis](https://redis.io/) as cache backend, for example `redis://localhost:6379/0`.
- **CACHE_REDIS_URL** (<span style="color:green">optional</span>): Direct Redis cache configuration. If both `REDIS_URL` and this are set, this takes precedence.
- **SESSION_REDIS_URL** (<span style="color:green">optional</span>): Redis connection string specifically for session storage in multi-worker/multi-threaded environments (Gunicorn, Waitress). If not set, falls back to `CACHE_REDIS_URL` or `REDIS_URL` for session storage.
- **CACHE_MEMCACHED_SERVERS** (<span style="color:green">optional</span>): Connection string to use [Memcached](https://memcached.org/) as cache backend, for example `127.0.0.1:11211`.
- **NOW_LMS_MEMORY_CACHE** (<span style="color:green">optional</span>): Set to `1` to enable in-memory caching (not recommended for production).

### Application Behavior

- **NOW_LMS_AUTO_MIGRATE** (<span style="color:green">optional</span>): Set to `1` to run database migrations at app startup.
- **NOW_LMS_FORCE_HTTPS** (<span style="color:green">optional</span>): Set to `1` to force the app to run in HTTPS mode.
- **NOW_LMS_DEMO_MODE** (<span style="color:yellow">development</span>): Set to `1` to enable demo mode for testing and demonstrations.

### Database Connection Pool (Optional)

These options only apply when `DATABASE_URL` points to PostgreSQL or MySQL/MariaDB. SQLite ignores them because it
does not use a connection pool. Invalid, zero or negative values fall back to the documented default instead of
breaking startup.

- **NOW_LMS_DB_POOL_SIZE** (<span style="color:green">optional</span>): Number of persistent connections kept open per process. Defaults to `5`.
- **NOW_LMS_DB_MAX_OVERFLOW** (<span style="color:green">optional</span>): Extra connections allowed while the pool is saturated. Defaults to `10`.
- **NOW_LMS_DB_POOL_RECYCLE** (<span style="color:green">optional</span>): Seconds after which a connection is recycled, so long-lived workers do not
  keep connections that the database server already closed. Defaults to `1800` (30 minutes).

### Uploads and Resource Limits

- **NOW_LMS_MAX_CONTENT_LENGTH** (<span style="color:green">optional</span>): Maximum accepted request body size in bytes (Flask
  `MAX_CONTENT_LENGTH`). Defaults to `134217728` (128 MiB). Invalid, zero or negative values fall back to the default.
  When both are present this variable takes precedence over a `MAX_CONTENT_LENGTH` entry in a configuration file.
  WebVTT subtitle uploads are additionally capped at 5 MiB per file.
- **NOW_LMS_PDF_CONCURRENCY** (<span style="color:green">optional</span>): Maximum number of certificate PDF renderings executed at the same time in
  the isolated PDF worker. Defaults to `1`.
- **NOW_LMS_PDF_TIMEOUT** (<span style="color:green">optional</span>): Seconds allowed for a single PDF rendering before it is aborted. Defaults to `90`.

### File Storage and Directories

- **NOW_LMS_DATA_DIR** (<span style="color:purple">recommended</span>): Directory to save user-uploaded files and system data, must be writable by the main app process. **IMPORTANT**: This variable MUST be set as an environment variable and CANNOT be set in config files because it is read during early module initialization before config files are loaded. You MUST backup this directory in the same way you backup the system database.
- **NOW_LMS_THEMES_DIR** (<span style="color:purple">recommended</span>): Directory to save custom user themes. **IMPORTANT**: This variable MUST be set as an environment variable and CANNOT be set in config files because it is read during early module initialization. Note that static files like .js or .css are not served from the themes directory and should be placed in the directory "static/files/public/themes" most of the time.

### Localization and Regional Settings

- **NOW_LMS_LANG** (<span style="color:green">optional</span>): Default language for the system. Available options: `en` (English), `es` (Spanish), `pt_BR` (Portuguese Brazil). Defaults to `en` in production, `es` in testing.
- **NOW_LMS_TIMEZONE** (<span style="color:green">optional</span>): Default timezone for the system. Must be a valid timezone identifier (e.g., `UTC`, `America/New_York`, `Europe/Madrid`). Defaults to `UTC`.
- **NOW_LMS_CURRENCY** (<span style="color:green">optional</span>): Default currency for paid courses. Uses standard currency codes (e.g., `USD`, `EUR`, `MXN`). Defaults to `USD`.

### Email Configuration

- **MAIL_SERVER** (<span style="color:green">optional</span>): SMTP server hostname for sending emails.
- **MAIL_PORT** (<span style="color:green">optional</span>): SMTP server port (typically 25, 465, or 587).
- **MAIL_USERNAME** (<span style="color:green">optional</span>): Username for SMTP authentication.
- **MAIL_PASSWORD** (<span style="color:green">optional</span>): Password for SMTP authentication.
- **MAIL_USE_TLS** (<span style="color:green">optional</span>): Set to `True` to use TLS encryption.
- **MAIL_USE_SSL** (<span style="color:green">optional</span>): Set to `True` to use SSL encryption.
- **MAIL_DEFAULT_SENDER** (<span style="color:green">optional</span>): Default email address for system emails.

### Server Configuration

- **LMS_PORT** (<span style="color:green">optional</span>): Port number for the LMS server (when using lmsctl).
- **PORT** (<span style="color:green">optional</span>): Alternative port configuration (used in cloud environments like Heroku).
- **NOW_LMS_WORKERS** / **WORKERS** (<span style="color:green">optional</span>): Number of worker processes for Gunicorn (when using `lmsctl serve --wsgi-server gunicorn`). If not set, automatically calculated based on available RAM and CPU cores using the formula: `min((cpu_count * 2) + 1, available_ram_mb / worker_memory_mb)`, adjusted by thread count if threads > 1. See [RAM Optimization Guide](blog/posts/ram-optimization-guide) for detailed examples. **Note**: Waitress (the default WSGI server) is single-process and does not use this setting; it only uses threads for concurrency.
- **NOW_LMS_THREADS** / **THREADS** (<span style="color:green">optional</span>): Number of threads for concurrent request handling. Defaults to automatically calculated based on available resources. **For Waitress** (default): Sets the total number of worker threads in the single process. **For Gunicorn**: Sets threads per worker process; when threads > 1, the worker count is automatically reduced to compensate for memory usage (workers = optimal_workers / threads) and uses `gthread` worker class. See [RAM Optimization Guide](blog/posts/ram-optimization-guide) for best practices.
- **NOW_LMS_WORKER_MEMORY_MB** / **WORKER_MEMORY_MB** (<span style="color:green">optional</span>): Estimated memory usage per worker process in MB (default: 200). Used in automatic worker/thread calculation to ensure the system doesn't run out of RAM. For Gunicorn, this affects worker count calculation. For Waitress, this helps determine optimal thread count. Measure actual usage and adjust accordingly. See [RAM Optimization Guide](blog/posts/ram-optimization-guide) for measurement techniques.

### Development and Debugging

- **LOG_LEVEL** (<span style="color:purple">recommended</span>): Available log levels are: `TRACE`, `DEBUG`, `INFO`,
  `WARNING`, `ERROR`. Logs are sent to standard output by default. Defaults to `INFO`.
- **CI** (<span style="color:yellow">development</span>): Set to enable testing mode (uses in-memory database).
- **DEBUG** (<span style="color:yellow">development</span>): Enable Flask debug mode.
- **FLASK_ENV** (<span style="color:yellow">development</span>): Flask environment setting.

### Initial Setup (Temporary)

- **ADMIN_USER** (<span style="color:yellow">initial setup only</span>): Username for the initial administrator account. Only used during database initial setup. Defaults to `lms-admin`.
- **ADMIN_PSWD** (<span style="color:yellow">initial setup only</span>): Password for the initial administrator account. Only used during database initial setup. Defaults to `lms-admin`.
- **LMS_USER** (<span style="color:yellow">initial setup only</span>): Alternative to `ADMIN_USER` for backward compatibility.
- **LMS_PSWD** (<span style="color:yellow">initial setup only</span>): Alternative to `ADMIN_PSWD` for backward compatibility.

### Special Environment Detection

- **DYNO** (<span style="color:blue">automatic</span>): Automatically detected in Heroku environments to adjust database configuration.
- **PYTEST_CURRENT_TEST** (<span style="color:blue">automatic</span>): Automatically detected during testing to use in-memory database.

### Configuration File Support

- **NOW_LMS_CONFIG** (<span style="color:green">optional</span>): Path to custom configuration file. When set, NOW-LMS will load configuration from this file instead of searching default locations.

## Recommended profile for small VPS instances (1-2 GB RAM)

The following profile keeps resident memory predictable on small hosts. It is a starting point to validate on staging
with realistic assets, simultaneous logins and database traffic; it does not establish a minimum host size, and nginx,
the database, Redis and the OS must be budgeted separately.

```sh
export NOW_LMS_WORKERS=2
export NOW_LMS_THREADS=2
export NOW_LMS_PDF_CONCURRENCY=1
export NOW_LMS_PDF_TIMEOUT=90
export NOW_LMS_DB_POOL_SIZE=2
export NOW_LMS_DB_MAX_OVERFLOW=1
export NOW_LMS_DB_POOL_RECYCLE=1800
export NOW_LMS_MEMORY_CACHE=0
```

Notes:

- Keep `NOW_LMS_MEMORY_CACHE=0` so an extra in-process cache is not created; the optional filesystem cache prunes at
  128 entries, which is not a byte limit.
- Use one Unix service account and the same private disk-backed `TMPDIR` across workers so PDF locking and output files
  work as expected, and keep the reverse proxy read timeout above `NOW_LMS_PDF_TIMEOUT`.
- With two workers the pool settings above allow up to six worker connections per engine (2 × (2 + 1)), plus the
  master, maintenance and other processes.
- Migrations are not imported by web workers anymore; `flask db ...`, `lmsctl database migrate` and
  `NOW_LMS_AUTO_MIGRATE=1` keep working unchanged.
