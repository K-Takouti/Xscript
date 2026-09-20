from xscript.constants import H, PI

# TODO Find good names 


def phy_momentum_from_wavelength(wavelength_m):
    ''' Returns Impuls P = h/ lambda '''
    return H / wavelength_m

def phy_energy_from_wavelength(wavelength_m, mass_kg):
    ''' Recoil energy '''
    return ( phy_momentum_from_wavelength(wavelength_m) **2 ) / (2 * mass_kg) 