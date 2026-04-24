"""Seed simulated device data for demo purposes."""
import asyncio
import random
from datetime import datetime, timedelta

from app.database import async_session
from app.models import Device, DeviceHeartbeat, DeviceAlert, RecordingSession
from sqlalchemy import select


SIMULATED_DEVICES = [
    {
        "device_sn": "DEV-001",
        "status": "online",
        "description": "主采集设备 - 状态良好",
        "battery_base": 85.0,
        "fps_base": 30.0,
        "fps_std": 0.5,
        "issues": False,
    },
    {
        "device_sn": "DEV-002",
        "status": "online",
        "description": "副采集设备 - 偶有帧率波动",
        "battery_base": 62.0,
        "fps_base": 29.5,
        "fps_std": 2.0,
        "issues": True,
    },
    {
        "device_sn": "DEV-003",
        "status": "degraded",
        "description": "实验室设备 - 电池偏低",
        "battery_base": 28.0,
        "fps_base": 28.0,
        "fps_std": 3.0,
        "issues": True,
    },
    {
        "device_sn": "DEV-004",
        "status": "online",
        "description": "备用设备 - 正常运行",
        "battery_base": 95.0,
        "fps_base": 30.0,
        "fps_std": 0.3,
        "issues": False,
    },
]


async def seed():
    async with async_session() as db:
        # Clean up old devices not linked to real sessions
        result = await db.execute(select(RecordingSession.device_sn).distinct())
        real_sns = {r[0] for r in result.all()}
        all_devices = await db.execute(select(Device))
        for d in all_devices.scalars().all():
            if d.device_sn not in real_sns and d.device_sn not in [dev["device_sn"] for dev in SIMULATED_DEVICES]:
                await db.delete(d)
        await db.commit()

        # Clean old heartbeats
        old_heartbeats = await db.execute(select(DeviceHeartbeat))
        for h in old_heartbeats.scalars().all():
            await db.delete(h)

        # Clean old alerts
        old_alerts = await db.execute(select(DeviceAlert))
        for a in old_alerts.scalars().all():
            await db.delete(a)
        await db.commit()

        now = datetime.utcnow()
        twenty_four_hours_ago = now - timedelta(hours=24)

        for dev_cfg in SIMULATED_DEVICES:
            sn = dev_cfg["device_sn"]

            # Create device
            device = Device(
                device_sn=sn,
                status=dev_cfg["status"],
                last_heartbeat=now,
            )
            db.add(device)

            # Generate 24h heartbeats, one per hour
            for hour in range(24):
                ts = twenty_four_hours_ago + timedelta(hours=hour)
                noise = random.gauss(0, dev_cfg["fps_std"])
                fps = max(0, min(30, dev_cfg["fps_base"] + noise))
                battery = max(5, min(100, dev_cfg["battery_base"] - hour * random.uniform(0.1, 0.5) + random.gauss(0, 1)))

                is_ok = fps > 25 and battery > 10

                hb = DeviceHeartbeat(
                    device_sn=sn,
                    timestamp=ts,
                    is_ok=is_ok,
                    battery=round(battery, 1),
                    fps=round(fps, 1),
                    details={"cpu_temp": random.randint(40, 65), "disk_usage": random.randint(30, 70)},
                )
                db.add(hb)

            # Add some alerts for devices with issues
            if dev_cfg["issues"]:
                alerts = [
                    {
                        "alert_type": "fps_drop",
                        "severity": "warning",
                        "message": f"{sn}: 帧率波动，最低降至 {fps:.0f}fps",
                        "triggered_at": now - timedelta(hours=random.randint(1, 6)),
                    },
                ]
                if dev_cfg["battery_base"] < 40:
                    alerts.append({
                        "alert_type": "low_battery",
                        "severity": "critical",
                        "message": f"{sn}: 电池电量低于30%",
                        "triggered_at": now - timedelta(hours=random.randint(1, 3)),
                    })
                for alert_data in alerts:
                    alert = DeviceAlert(
                        device_sn=sn,
                        **alert_data,
                    )
                    db.add(alert)

        # Link existing sessions to simulated devices
        sessions = await db.execute(select(RecordingSession))
        session_list = sessions.scalars().all()
        for i, s in enumerate(session_list):
            dev = SIMULATED_DEVICES[i % len(SIMULATED_DEVICES)]
            s.device_sn = dev["device_sn"]

        await db.commit()
        print(f"Seeded {len(SIMULATED_DEVICES)} devices with 24h heartbeats, alerts, and linked {len(session_list)} sessions")


if __name__ == "__main__":
    asyncio.run(seed())
