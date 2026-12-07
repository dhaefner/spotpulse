from datetime import date

from sqlalchemy.orm import Session

from src.spotpulse.models import Chart

class ChartRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, delivery_date: date) -> Chart | None:
        return self.db.get(Chart, delivery_date)

    def get_image(self, delivery_date: date) -> bytes | None:
        chart = self.get(delivery_date)
        return chart.image if chart else None

    def exists(self, delivery_date: date) -> bool:
        return self.get(delivery_date) is not None

    def save(self, delivery_date: date, image: bytes) -> Chart:
        """Creates or replaces the chart (one chart per day)"""
        chart = self.get(delivery_date)
        if chart is None:
            chart = Chart(delivery_date=delivery_date, image=image)
            self.db.add(chart)
        else:
            chart.image = image

        self.db.flush()
        return chart

    def delete(self, delivery_date: date) -> bool:
        chart = self.get(delivery_date)
        if chart is None:
            return False
        self.db.delete(chart)
        self.db.flush()
        return True