from flask import Flask, render_template, request, redirect, url_for, flash
import pymysql.cursors
from datetime import date
import os


app = Flask(__name__)
# SECRET KEY is required for flashing messages and session management
app.secret_key = 'a_very_secret_and_long_key_for_mahila_astha_app'

# --- MySQL Configuration ---
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_USER = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "sanket@2004")
DB_NAME = os.environ.get("DB_NAME", "Mahila_Astha")



def get_db_connection():
    """Establishes a connection to the MySQL database."""
    try:
        conn = pymysql.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            cursorclass=pymysql.cursors.DictCursor
        )
        return conn
    except pymysql.err.OperationalError as e:
        print(f"Error connecting to MySQL: {e}. Check your credentials and ensure MySQL is running.")
        raise


def get_admin_connection():
    """Connects without specifying a database, used for initial DB creation."""
    try:
        conn = pymysql.connect(
            host=DB_HOST,
            user=DB_USER,
            password=DB_PASSWORD,
        )
        return conn
    except pymysql.err.OperationalError as e:
        print(f"Error connecting to MySQL for admin tasks: {e}.")
        raise


# ---------- DB INIT (run once) ----------
def init_db():
    """Initializes the database and creates tables using the MySQL syntax."""
    # 1. Create the database itself
    try:
        admin_conn = get_admin_connection()
        with admin_conn.cursor() as cursor:
            # Create database if it doesn't exist
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
            admin_conn.commit()
    except Exception as e:
        print(f"Could not create database {DB_NAME}. Error: {e}")
        return

    # 2. Create tables within the database
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INT PRIMARY KEY AUTO_INCREMENT,
                customer_code VARCHAR(20) UNIQUE,
                name VARCHAR(100) NOT NULL,
                mobile VARCHAR(15),
                address VARCHAR(255),
                business_name VARCHAR(100),
                start_date DATE,
                daily_amount DECIMAL(10, 2),
                status VARCHAR(10) DEFAULT 'Active'
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS agents (
                id INT PRIMARY KEY AUTO_INCREMENT,
                agent_code VARCHAR(10) UNIQUE,
                name VARCHAR(100) NOT NULL,
                mobile VARCHAR(15)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS collections (
                id INT PRIMARY KEY AUTO_INCREMENT,
                date DATE NOT NULL,
                customer_id INT NOT NULL,
                agent_id INT,
                amount DECIMAL(10, 2) NOT NULL,
                remarks VARCHAR(255),
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT,
                FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE SET NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

        conn.commit()
    finally:
        conn.close()


# ---------- ROUTES ----------

@app.route("/")
def home():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM customers WHERE status='Active'")
            total_customers = cur.fetchone()["total"]

            today = date.today().isoformat()
            cur.execute("SELECT COALESCE(SUM(amount), 0) AS total FROM collections WHERE date=%s", (today,))
            today_total = cur.fetchone()["total"]
    finally:
        conn.close()

    return render_template("home.html",
                           total_customers=total_customers,
                           today_total=today_total,
                           today=today)


# ----- Customers -----

@app.route("/customers")
def customers():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Show all customers (including inactive). If you want to hide deleted, add WHERE status!='Deleted'
            cur.execute("SELECT * FROM customers ORDER BY id DESC")
            customers = cur.fetchall()
    finally:
        conn.close()

    return render_template("customers.html", customers=customers)


@app.route("/customers/add", methods=["GET", "POST"])
def add_customer():
    if request.method == "POST":
        name = request.form["name"]
        mobile = request.form["mobile"]
        address = request.form["address"]
        business_name = request.form["business_name"]
        daily_amount = request.form["daily_amount"]
        start_date = request.form["start_date"]

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO customers (customer_code, name, mobile, address, business_name, daily_amount, start_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (None, name, mobile, address, business_name, daily_amount, start_date))
            conn.commit()
            flash("Customer added successfully!", "success")
        except Exception as e:
            print("Error adding customer:", e)
            flash(f"Error adding customer: {e}", "danger")
        finally:
            conn.close()

        return redirect(url_for("customers"))

    return render_template("add_customer.html")


# ----- Customer Status Update -----

@app.route("/customers/<int:customer_id>/status", methods=["POST"])
def update_customer_status(customer_id):
    print("✅ Status update route triggered")
    print("Customer ID:", customer_id)
    print("POST Data:", request.form)

    new_status = request.form.get("status")
    print("New Status:", new_status)

    # Only allow Active / Inactive through this route
    if new_status not in ("Active", "Inactive"):
        print(f"⚠️ Invalid status received: {new_status}. Redirecting.")
        flash(f"Invalid status specified: {new_status}", "warning")
        return redirect(url_for("customers"))

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE customers SET status = %s WHERE id = %s",
                (new_status, customer_id)
            )
        conn.commit()
        print("✅ Status updated in DB")
        flash(f"Customer status updated to '{new_status}'.", "success")
    except Exception as e:
        print(f"❌ Error updating customer status for ID {customer_id}: {e}")
        flash("Error updating customer status.", "danger")
    finally:
        conn.close()

    return redirect(url_for("customers"))


# ----- Delete Customer Permanently -----

@app.route("/customers/<int:customer_id>/delete", methods=["POST"])
def delete_customer(customer_id):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # 1) Get customer name for message
            cur.execute("SELECT name FROM customers WHERE id = %s", (customer_id,))
            customer = cur.fetchone()
            customer_name = customer['name'] if customer else f"ID {customer_id}"

            # 2) Delete all collections of this customer
            cur.execute(
                "DELETE FROM collections WHERE customer_id = %s",
                (customer_id,)
            )

            # 3) Delete the customer itself
            cur.execute(
                "DELETE FROM customers WHERE id = %s",
                (customer_id,)
            )

        conn.commit()
        flash(f"Customer '{customer_name}' and all their collection records have been permanently deleted.", "success")

    except Exception as e:
        print(f"❌ Error deleting customer ID {customer_id}: {e}")
        flash("Error deleting customer.", "danger")
    finally:
        conn.close()

    return redirect(url_for("delete_customers_page"))


@app.route("/customers/delete-page")
def delete_customers_page():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Show all customers; you can filter if you want only Active
            cur.execute("SELECT * FROM customers ORDER BY id DESC")
            customers = cur.fetchall()
    finally:
        conn.close()

    return render_template("delete_customers.html", customers=customers)



# ----- Agents Management -----

@app.route("/agents")
def agents():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM agents ORDER BY name")
            agents = cur.fetchall()
    finally:
        conn.close()
    return render_template("agents.html", agents=agents)


@app.route("/agents/add", methods=["GET", "POST"])
def add_agent():
    if request.method == "POST":
        name = request.form["name"]
        mobile = request.form["mobile"]
        agent_code = request.form.get("agent_code")

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO agents (agent_code, name, mobile)
                    VALUES (%s, %s, %s)
                """, (agent_code or None, name, mobile))
            conn.commit()
            flash("Agent added successfully!", "success")
        except Exception as e:
            print("Error adding agent:", e)
            flash(f"Error adding agent: {e}", "danger")
        finally:
            conn.close()

        return redirect(url_for("agents"))

    return render_template("add_agent.html")


@app.route("/agents/<int:agent_id>/delete", methods=["POST"])
def delete_agent(agent_id):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Fetch agent name before deletion for feedback message
            cur.execute("SELECT name FROM agents WHERE id = %s", (agent_id,))
            agent = cur.fetchone()
            agent_name = agent['name'] if agent else f"ID {agent_id}"

            cur.execute(
                "DELETE FROM agents WHERE id = %s",
                (agent_id,)
            )

        conn.commit()
        flash(f"Agent '{agent_name}' permanently deleted. Associated collections are now unassigned.", "success")
    except Exception as e:
        print(f"❌ Error deleting agent ID {agent_id}: {e}")
        flash("Error deleting agent.", "danger")
    finally:
        conn.close()

    return redirect(url_for("agents"))


# ----- Daily Collection Entry -----

@app.route("/collections/add", methods=["GET", "POST"])
def add_collection():
    conn = get_db_connection()
    today_date = date.today().isoformat()

    # Fetch customers and agents for the form
    with conn.cursor() as cur:
        cur.execute("SELECT id, name FROM customers WHERE status='Active'")
        customers = cur.fetchall()
        cur.execute("SELECT id, name FROM agents")
        agents = cur.fetchall()

    if request.method == "POST":
        # Separate connection for POST request processing
        post_conn = get_db_connection()
        date_val = request.form["date"]
        customer_id = request.form["customer_id"]
        agent_id = request.form.get("agent_id")
        amount = request.form["amount"]
        remarks = request.form.get("remarks")

        try:
            formatted_amount = float(amount)
        except ValueError:
            formatted_amount = 0.00
            flash("Invalid amount entered.", "danger")
            post_conn.close()
            return redirect(url_for("add_collection"))

        try:
            with post_conn.cursor() as cur:
                cur.execute("SELECT name FROM customers WHERE id = %s", (customer_id,))
                customer_row = cur.fetchone()
                customer_name = customer_row['name'] if customer_row else 'Customer'

                cur.execute("""
                    INSERT INTO collections (date, customer_id, agent_id, amount, remarks)
                    VALUES (%s, %s, %s, %s, %s)
                """, (date_val, customer_id, agent_id if agent_id else None, amount, remarks))

            post_conn.commit()
            flash(f"Collection of ₹{formatted_amount:.2f} recorded for {customer_name}.", "success")
        except Exception as e:
            print(f"Error adding collection: {e}")
            flash("Error saving collection.", "danger")
        finally:
            post_conn.close()

        return redirect(url_for("add_collection", date=date_val))

    # GET Logic (Fetching today's collections for display)
    try:
        query_date = request.args.get('date', today_date)
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    coll.amount, coll.remarks,
                    cust.name AS customer_name,
                    ag.name AS agent_name
                FROM collections coll
                JOIN customers cust ON coll.customer_id = cust.id
                LEFT JOIN agents ag ON coll.agent_id = ag.id
                WHERE coll.date = %s
                ORDER BY coll.id DESC
            """, (query_date,))
            today_collections = cur.fetchall()

            cur.execute("SELECT COALESCE(SUM(amount), 0) AS total FROM collections WHERE date=%s", (query_date,))
            today_total = cur.fetchone()["total"]

        return render_template("add_collection.html",
                               customers=customers,
                               agents=agents,
                               today_date=query_date,
                               today_collections=today_collections,
                               today_total=today_total)
    finally:
        conn.close()


# ----- Report: Custom Date Range -----
@app.route("/reports/date-range", methods=["GET", "POST"])
def report_date_range():
    rows = []
    total = 0
    from_date = ""
    to_date = ""

    if request.method == "POST":
        from_date = request.form["from_date"]
        to_date = request.form["to_date"]

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                # ✅ Group by customer and sum amount
                cur.execute("""
                    SELECT 
                        cu.name AS customer_name,
                        COALESCE(SUM(c.amount), 0) AS total_amount
                    FROM collections c
                    JOIN customers cu ON c.customer_id = cu.id
                    WHERE c.date BETWEEN %s AND %s
                    GROUP BY cu.name
                    ORDER BY cu.name
                """, (from_date, to_date))
                rows = cur.fetchall()

                # ✅ Overall total in this date range
                cur.execute("""
                    SELECT COALESCE(SUM(amount),0) AS total
                    FROM collections
                    WHERE date BETWEEN %s AND %s
                """, (from_date, to_date))
                total = cur.fetchone()["total"]
        finally:
            conn.close()

    return render_template("report_date_range.html",
                           rows=rows, total=total,
                           from_date=from_date, to_date=to_date)



if __name__ == "__main__":
    init_db()
    app.run(debug=True)
