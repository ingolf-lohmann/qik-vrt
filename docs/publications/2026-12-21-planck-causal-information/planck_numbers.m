% CODATA 2022
hbar = 1.054571817e-34; c = 299792458; G = 6.67430e-11; kB = 1.380649e-23;
lP = sqrt(hbar*G/c^3);
tP = sqrt(hbar*G/c^5);
EP = sqrt(hbar*c^5/G);
TP = sqrt(hbar*c^5/G)/kB;   % Planck-Temperatur = EP/kB
ln2 = log(2);

% abgeleitete Modellgroessen bei r = lP
Emax   = lP*c^4/(2*G);               % = EP/2
Imax   = pi/ln2;                     % pi r^2/(lP^2 ln2) bei r=lP, in Bit
through= Imax/(2*tP);                % Durchsatz Bit/s
ML     = 2*Emax/(pi*hbar);           % Margolus-Levitin /s
TD     = hbar*c/(pi*kB*lP);          % Diamanttemperatur = TP/pi
Ierase = Emax/(kB*TD*ln2);           % loeschbare Bit
Pmax   = c^5/(4*G);                  % Leistung W
p_lP   = hbar/lP;                    % Impuls kg m/s
Land300= kB*300*ln2;                 % Landauer bei 300 K
kBln2  = kB*ln2;
nu_tick= 1/(2*tP);
nu_std = 1/(pi*tP);

names = {"l_P (m)","2 t_P (s)","E_max=E_P/2 (J)","Kapazitaet (Bit)", ...
 "Durchsatz (Bit/s)","Margolus-Levitin (1/s)","T_D (K)","loeschbar (Bit)", ...
 "Leistung c^5/4G (W)","Impuls hbar/l_P (kg m/s)","Landauer 300K (J)", ...
 "k_B ln2 (J/K)","2/pi","nu_tick (1/s)","nu_std (1/s)"};
calc = [lP, 2*tP, Emax, Imax, through, ML, TD, Ierase, Pmax, p_lP, Land300, kBln2, 2/pi, nu_tick, nu_std];
doc  = [1.616e-35, 1.078e-43, 9.78e8, 4.53, 4.20e43, 5.90e42, 4.51e31, 2.27, 9.07e51, 6.52, 2.87e-21, 9.57e-24, 0.64, 9.27e42, 5.90e42];

printf("%-26s %14s %14s %9s  %s\n","Groesse","berechnet","im Dokument","rel.Abw.","Status");
allok = true;
for i=1:numel(calc)
  rel = abs(calc(i)-doc(i))/abs(doc(i));
  st = "OK"; if rel > 0.01, st="PRUEFEN"; allok=false; end
  printf("%-26s %14.4g %14.4g %8.2f%%  %s\n", names{i}, calc(i), doc(i), 100*rel, st);
end
printf("\nGESAMT: %s\n", merge(allok,"alle Werte stimmen auf <1%% mit dem Dokument ueberein","Abweichungen oben"));
printf("Haelfte-Check: loeschbar/Kapazitaet = %.4f (erwartet 0.5)\n", Ierase/Imax);
