# Temperature scale correction

Adding 1 K to an absolute temperature of 1000 mK previously returned 1001 mK. The differential operand now converts to the absolute operand's multiplicative scale, giving 2000 mK. Rankine uses its own scale; Celsius and Fahrenheit retain differential-unit mapping. Both addition orders and subtraction have regression coverage.

The public Quantity API and unit strings are unchanged. Operations still reject incompatible kinds/dimensions and non-finite quantities. No raw Pint registry is exposed.

Validation: the new tests failed on the original revision for millikelvin and Rankine; lint, mypy and the full Python suite are required before the local commit. Scientific scope remains the documented quantity semantics; this is not certification of physical models.
