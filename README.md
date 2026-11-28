# Nassau Candy Product Profitability & Margin Analysis

## Run locally

1. Install Python 3.10 or newer.
2. Open a terminal in this project folder.
3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Start the Streamlit application:

   ```bash
   streamlit run app.py
   ```

5. Upload your Nassau Candy CSV or Excel dataset in the sidebar.

## Required columns

- `Product Name`
- `Sales`
- `Units`
- `Gross Profit`

Recommended additional columns:

- `Cost`
- `Division`
- `Order Date`
- `Region`
- `Ship Mode`
- `Order ID`

The application derives `Cost = Sales - Gross Profit` if Cost is not supplied. It retains repeated Order IDs because an order can contain multiple product lines.

## Included analysis

- Data cleaning and validation
- Revenue, gross profit, gross margin, profit per unit and units
- Product-level performance segmentation
- Division-level revenue and margin comparison
- Product profit Pareto analysis
- Cost-to-sales and low-margin diagnostics
- Interactive filters and CSV downloads
- Executive summary and suggested actions

## Important data note

This app assumes that the `Gross Profit` column is already calculated correctly in the source dataset. Confirm the source definition of gross profit and cost before using the results for business decisions. The app does not invent missing sales or profit values.
