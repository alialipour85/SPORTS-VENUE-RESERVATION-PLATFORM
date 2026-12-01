from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("schedules", "0003_weeklyavailabilityrule_gap_minutes"),
        ("bookings", "0002_persian_labels"),
    ]

    operations = [
        migrations.RunSQL(
            """
            CREATE FUNCTION preserve_booked_slot_identity() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF (NEW.facility_id, NEW.starts_at, NEW.ends_at)
                    IS DISTINCT FROM (OLD.facility_id, OLD.starts_at, OLD.ends_at)
                    AND EXISTS (SELECT 1 FROM bookings_reservation WHERE slot_id = OLD.id)
                THEN
                    RAISE EXCEPTION 'Booked slot identity and interval are immutable'
                        USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END;
            $$;
            CREATE TRIGGER preserve_booked_slot_identity
            BEFORE UPDATE OF facility_id, starts_at, ends_at ON schedules_timeslot
            FOR EACH ROW EXECUTE FUNCTION preserve_booked_slot_identity();
            """,
            """
            DROP TRIGGER preserve_booked_slot_identity ON schedules_timeslot;
            DROP FUNCTION preserve_booked_slot_identity();
            """,
        ),
    ]
