import time

from django.core.management.base import BaseCommand

from charts import data_engine


class Command(BaseCommand):
    help = "Parse XAUUSD.csv once and pre-build the parquet cache for every timeframe."

    def handle(self, *args, **options):
        t0 = time.time()
        self.stdout.write("Loading raw CSV...")
        data_engine._load_raw()
        self.stdout.write(self.style.SUCCESS(f"  raw data loaded in {time.time() - t0:.1f}s"))

        for tf in data_engine.TIMEFRAMES:
            t1 = time.time()
            df = data_engine.get_timeframe(tf)
            self.stdout.write(
                self.style.SUCCESS(f"  {tf:>3}: {len(df):>10,} bars  ({time.time() - t1:.1f}s)")
            )

        earliest, latest = data_engine.data_bounds()
        self.stdout.write(f"Data range: {earliest} -> {latest}")
        self.stdout.write(self.style.SUCCESS(f"Done in {time.time() - t0:.1f}s"))
