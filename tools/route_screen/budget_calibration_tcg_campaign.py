"""Prospectively adopted TCG settings for Clean calibration only."""
from budget_calibration_180_campaign import BudgetCalibrationCampaign

class TCGCalibrationCampaign(BudgetCalibrationCampaign):
    def settings(self,role):
        value=super().settings(role)
        if value['accelerator']!='tcg,thread=single' or value['boot_seconds']!=600:
            raise ValueError('Reviewed TCG environment required')
        return value
