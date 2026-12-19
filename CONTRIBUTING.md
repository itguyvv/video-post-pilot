# Contributing

Open a focused issue or pull request. Include the operating system, browser version and a minimal reproduction using synthetic data. Keep production accounts, access tokens and real media out of the repository.

Run the test suite from a virtual environment after installing the project.

~~~sh
python -m unittest discover -s tests -v
~~~

Set VPP_BROWSER_TEST=1 with Chrome installed to include the intercepted upload page. Keep the network isolated in browser tests. Provide a fixture for changes to field matching, account checks or receipt detection. Update both READMEs when changing the user workflow.
