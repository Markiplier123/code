# Processed Display Messages for Write Suspension Height Values

Below are the processed display messages from the JSON file. Only messages with resolved static variables are included. Plain text messages and those with dynamic variables are excluded.

## Step 5: Intro2
**Original Message**:
"This routine will set the ride height to an Uncalibrated Normal Ride Height. <br/>Once in the Uncalibrated Normal Ride Height, you will be prompted to take the Curb Height measurements then enter the measured suspension height values.<br/>$moveToNormHeight"<br>"(Alert) <b>Please Note: By Selecting Continue, This Routine Will Clear The Current Ride Height Values</b>"

**Processed Message**:
"This routine will set the ride height to an Uncalibrated Normal Ride Height. 
Once in the Uncalibrated Normal Ride Height, you will be prompted to take the Curb Height measurements then enter the measured suspension height values.
"Once the suspension height values have been entered, the vehicle will move to a Calibrated Normal Ride Height.
Press Continue to begin proceedure.""<br>"(Alert) **Please Note: By Selecting Continue, This Routine Will Clear The Current Ride Height Values**"
*(Note: Resolved variables: $moveToNormHeight from resolve_text_string steps.)*

## Step 17.1.3: 
**Original Message**:
""<br>"(Alert) <b>The vehicle did not achieve Normal Ride Height in a specific amount of time according to the ASCM. Please check the air suspension system for:<br/>$thingsToCheck"

**Processed Message**:
""<br>"(Alert) <b>The vehicle did not achieve Normal Ride Height in a specific amount of time according to the ASCM. Please check the air suspension system for:
"Ã¢â‚¬Â¢ Leaks
Ã¢â‚¬Â¢ Line Restrictions
Ã¢â‚¬Â¢ Wiring, Connector or Power Distribution Issues
Ã¢â‚¬Â¢ Proper Pump or Valve Block Operation""
*(Note: Resolved variables: $thingsToCheck from resolve_text_string steps.)*

## Step 25.2.1: Invalid Characters
**Original Message**:
""<br>"(Alert) <b>Invalid characters entered for the measurement.<br/>Valid characters must be a positive whole number</b><br/>$exMeasTxt<br/> Please re-enter the measurement."

**Processed Message**:
""<br>"(Alert) <b>Invalid characters entered for the measurement.
Valid characters must be a positive whole number</b>
"<b>Example:
BAD Value: 180.75 OR -180 OR 180mm
GOOD Value: 180</b>"
 Please re-enter the measurement."
*(Note: Resolved variables: $exMeasTxt from resolve_text_string steps.)*

## Additional Notes
- Only messages with resolved static variables are included.
- HTML-like tags (e.g., <br/>, <b>) are processed for markdown readability.
