import os


def start(files_dir, port, app_secret, setup_code):
    """Ponto de entrada chamado pelo Kotlin via Chaquopy em thread de fundo."""
    db_path = os.path.join(files_dir, "financas.db")
    backup_dir = os.path.join(files_dir, "backups")
    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

    os.environ["DB_PATH"] = db_path
    os.environ["BACKUP_DIR"] = backup_dir
    os.environ["STATIC_DIR"] = static_dir
    os.environ["HOST"] = "127.0.0.1"
    os.environ["PORT"] = str(int(port))
    os.environ["APP_SECRET"] = app_secret or ""
    if setup_code:
        os.environ["APP_SETUP_CODE"] = setup_code

    import server

    server.start_embedded_server(
        db_path=db_path,
        backup_dir=backup_dir,
        static_dir=static_dir,
        port=int(port),
        app_secret=app_secret,
        setup_code=setup_code,
    )


def is_setup_complete(files_dir):
    """Verifica se o setup inicial já foi concluído no banco."""
    db_path = os.path.join(files_dir, "financas.db")
    if not os.path.exists(db_path):
        return False
    os.environ["DB_PATH"] = db_path
    import server

    server.DB_PATH = db_path
    try:
        return bool(server.is_setup_complete())
    except Exception:
        return False
