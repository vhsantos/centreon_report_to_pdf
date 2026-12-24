from setuptools import setup

with open('README.md') as f:
    long_description = f.read()

setup(
    name='centreon_report_to_pdf',
    packages=['centreon_report_to_pdf'],
    version='1.6.0',
    description='Generate a PDF from the Centreon dashboard and optionally send it by email',
    long_description=long_description,
    long_description_content_type="text/markdown",
    author='Victor Hugo dos Santos',
    author_email='listas.vhs@gmail.com',
    url='https://github.com/vhsantos/centreon_report_to_pdf',
    download_url='https://github.com/vhsantos/centreon_report_to_pdf/archive/v1.6.0.tar.gz',
    keywords='centreon report pdf email dashboard',
    license='MIT',
    license_files=['LICENSE'],
    python_requires='>=3.11',
    classifiers=["Programming Language :: Python :: 3",
                 "Programming Language :: Python :: 3.11",
                 "Programming Language :: Python :: 3.12",
                 "Programming Language :: Python :: 3.13",
                 "Programming Language :: Python :: 3.14",
                 "Topic :: System :: Monitoring",
                 "Development Status :: 6 - Mature", "Intended Audience :: System Administrators",
                 "Operating System :: OS Independent", "Environment :: Console"],
    install_requires=[
        'pandas>=3.0,<4',
        'reportlab>=4.1,<6',
        'requests>=2.32.4,<3',
        'python-dateutil>=2.8.2,<5',
        'tzdata',
    ],
    entry_points={
        'console_scripts': ['centreon_report_to_pdf = centreon_report_to_pdf.centreon_report_to_pdf:main'],
    },
    include_package_data=True
)
