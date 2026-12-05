"""Arranque local para probar reservas en una copia de Neon confirmada."""

import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host_neon", help="Host completo de la copia aprobada")
    args = parser.parse_args()

    os.environ.update(
        OUTBOX_ENTREGA_ACTIVA="false",
        OUTBOX_WORKER_ACTIVO="false",
        SUBSCRIPTION_CYCLE_WORKER_ENABLED="false",
        BILLING_CU36_WORKER_ENABLED="false",
        EMAIL_ENABLED="false",
        SMS_PROVIDER="console",
        FCM_PROJECT_ID="",
        FCM_SERVICE_ACCOUNT_JSON="",
        GOOGLE_APPLICATION_CREDENTIALS="",
        VAPID_PRIVATE_KEY="",
        VAPID_PUBLIC_KEY="",
        CU17_FCM_PROJECT_ID="",
        CU17_FCM_SERVICE_ACCOUNT_FILE="",
        STRIPE_SECRET_KEY="",
        STRIPE_WEBHOOK_SECRET="",
        STRIPE_PUBLISHABLE_KEY="",
        STORAGE_BACKEND="local",
        AWS_EC2_METADATA_DISABLED="true",
    )

    from app.core.database import async_engine, engine

    url = engine.url
    if (
        not args.host_neon.endswith(".neon.tech")
        or url.host != args.host_neon
        or async_engine.url.host != args.host_neon
        or url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}
    ):
        raise SystemExit("El motor no identifica la copia de Neon confirmada con TLS.")

    import uvicorn

    print(f"Validación local en 127.0.0.1:8000, base {url.database}, host {url.host}", flush=True)
    # Los planificadores de backups, notificaciones, suscripciones y liquidación
    # se registran en el lifespan normal del backend.
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, lifespan="off")


if __name__ == "__main__":
    main()
